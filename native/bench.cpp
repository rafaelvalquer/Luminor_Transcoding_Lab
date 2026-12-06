extern "C" {
#include <bcg729/encoder.h>
#include <bcg729/decoder.h>
#ifdef LAB_DECODER_BATCH
#include "decoder_batch.h"
#endif
}
#include "luminor_runtime.h"
#include "cpu.hpp"
#include <algorithm>
#include <array>
#include <atomic>
#include <cerrno>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <iostream>
#include <iomanip>
#include <memory>
#include <random>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
#ifdef _WIN32
#ifndef NOMINMAX
#define NOMINMAX
#endif
#include <windows.h>
#else
#include <time.h>
#include <pthread.h>
#include <sched.h>
#endif
#ifdef LAB_CANDIDATE
#include "luminor_soa.h"
extern "C" void luminorBatchEncode(bcg729EncoderChannelContextStruct**,const int16_t**,uint8_t**,uint8_t*,int,int);
#endif
using Clock=std::chrono::steady_clock; using namespace std::chrono;
static int64_t monotonic_ns(Clock::time_point point){
 return duration_cast<nanoseconds>(point.time_since_epoch()).count();
}
using PCM=std::array<int16_t,80>; using G711=std::array<uint8_t,80>; using G729=std::array<uint8_t,10>;
static uint8_t alaw(int16_t v){int p=v,mask=p>=0?0xD5:0x55;if(p<0)p=-p-1; p>>=3;int seg=0;for(int x=p>>5;x;x>>=1)seg++;if(seg>7)return 0x7f^mask;int q=seg<2?(p>>1)&15:(p>>seg)&15;return ((seg<<4)|q)^mask;}
static int16_t unalaw(uint8_t v){v^=0x55;int t=(v&15)<<4;int seg=(v&0x70)>>4;if(seg==0)t+=8;else if(seg==1)t+=0x108;else {t+=0x108;t<<=seg-1;}return (v&0x80)?t:-t;}
static uint8_t ulaw(int16_t v){int p=v,mask=p>=0?0xff:0x7f;if(p<0)p=-p-1;p=std::min(p,32635)+132;int seg=0;for(int x=p>>8;x;x>>=1)seg++;return ((seg<<4)|((p>>(seg+3))&15))^mask;}
static int16_t unulaw(uint8_t v){v=~v;int t=((v&15)<<3)+132;t<<=(v&0x70)>>4;return (v&0x80)?132-t:t-132;}
using Enc=std::unique_ptr<bcg729EncoderChannelContextStruct,decltype(&closeBcg729EncoderChannel)>;
using Dec=std::unique_ptr<bcg729DecoderChannelContextStruct,decltype(&closeBcg729DecoderChannel)>;
static Enc make_enc(){return Enc(initBcg729EncoderChannel(0),closeBcg729EncoderChannel);} static Dec make_dec(){return Dec(initBcg729DecoderChannel(),closeBcg729DecoderChannel);}
static double cpu_seconds(){
#ifdef _WIN32
 FILETIME a,b,k,u; if(!GetThreadTimes(GetCurrentThread(),&a,&b,&k,&u))throw std::runtime_error("Thread CPU clock unavailable");ULARGE_INTEGER x,y;x.LowPart=k.dwLowDateTime;x.HighPart=k.dwHighDateTime;y.LowPart=u.dwLowDateTime;y.HighPart=u.dwHighDateTime;return (x.QuadPart+y.QuadPart)*1e-7;
#else
 timespec t{};if(clock_gettime(CLOCK_THREAD_CPUTIME_ID,&t)!=0)throw std::runtime_error("Thread CPU clock unavailable");return t.tv_sec+t.tv_nsec*1e-9;
#endif
}
// Return false when a native wait had to fall back to the standard library.
static bool wait_until(Clock::time_point due){
 if(due<=Clock::now())return true;
#ifdef _WIN32
 constexpr DWORD high_resolution=0x00000002;
 struct Timer {
  HANDLE h=CreateWaitableTimerExW(nullptr,nullptr,high_resolution,TIMER_MODIFY_STATE|SYNCHRONIZE);
  ~Timer(){if(h)CloseHandle(h);}
 };
 static thread_local Timer timer;
 const auto left=duration_cast<nanoseconds>(due-Clock::now()).count();
 if(left<=0)return true;
 if(timer.h){
  LARGE_INTEGER interval;
  interval.QuadPart=-((left+99)/100);
  if(SetWaitableTimer(timer.h,&interval,0,nullptr,nullptr,FALSE)&&
     WaitForSingleObject(timer.h,INFINITE)==WAIT_OBJECT_0)return true;
 }
#elif defined(__linux__)
 const auto left=duration_cast<nanoseconds>(due-Clock::now());
 if(left<=nanoseconds::zero())return true;
 timespec next{};
 if(clock_gettime(CLOCK_MONOTONIC,&next)==0){
  const auto wall=seconds(next.tv_sec)+nanoseconds(next.tv_nsec)+left;
  next.tv_sec=duration_cast<seconds>(wall).count();
  next.tv_nsec=(wall-seconds(next.tv_sec)).count();
  int result;
  do{result=clock_nanosleep(CLOCK_MONOTONIC,TIMER_ABSTIME,&next,nullptr);}while(result==EINTR);
  if(result==0)return true;
 }
#endif
 std::this_thread::sleep_until(due);
 return false;
}
static void spin_until(Clock::time_point due){
 while(Clock::now()<due){
#if defined(__i386__) || defined(__x86_64__)
  __builtin_ia32_pause();
#endif
 }
}
struct Config {
 int calls=100,workers=1,seconds=10,warmup=2,ptime=20,batch=8,seed=174,numa=-1,scheduler_work=0;
 int channel_offset=0,channel_stride=1;
 int64_t sync_start_ns=0;
 std::string backend="baseline",mode="realtime",law="pcma",traffic="staggered",
             audio="synthetic",wav,decode_input,export_decode_input,direction="both",affinity="none",cpus,
             pipeline="full",timer="native";
 bool telemetry=true,checksum=true,private_corpus=false,wav_spread=false,spread_worker_phases=false;
 bool diagnose_wake=false;
};
static PCM synthetic(int stream,int f,int seed){PCM p{};std::mt19937 gen((uint32_t)seed*16777619u+(uint32_t)stream*7919u+f);for(int i=0;i<80;i++){double t=(f*80+i)/8000.0;double envelope=0.15+0.75*std::pow(std::sin(t*2.1+stream),2);double hz=110+stream*13+24*std::sin(t*2.3);double v=0;for(int h=1;h<=5;h++)v+=std::sin(6.283185307179586*hz*h*t+stream*.3*h)/h;p[i]=(int16_t)std::clamp(v*envelope*8500+((int)(gen()%801)-400),-32768.0,32767.0);}return p;}
static uint32_t le(const unsigned char*p,int n){uint32_t v=0;for(int i=0;i<n;i++)v|=(uint32_t)p[i]<<(8*i);return v;}
static std::vector<int16_t> read_wav(const std::string&path){std::ifstream f(path,std::ios::binary);if(!f)throw std::runtime_error("WAV unreadable");unsigned char h[12];if(!f.read((char*)h,12)||memcmp(h,"RIFF",4)||memcmp(h+8,"WAVE",4))throw std::runtime_error("Expected RIFF/WAVE");bool fmt=false;std::vector<int16_t> out;while(f.read((char*)h,8)){uint32_t len=le(h+4,4);if(len>100000000)throw std::runtime_error("WAV too large");if(!memcmp(h,"fmt ",4)){if(len<16)throw std::runtime_error("Invalid WAV fmt");std::vector<unsigned char>b(len);if(!f.read((char*)b.data(),len))throw std::runtime_error("Truncated WAV");if(le(b.data(),2)!=1||le(b.data()+2,2)!=1||le(b.data()+4,4)!=8000||le(b.data()+14,2)!=16)throw std::runtime_error("WAV must be PCM16 mono 8000 Hz");fmt=true;}else if(!memcmp(h,"data",4)){std::vector<unsigned char>b(len);if(!f.read((char*)b.data(),len))throw std::runtime_error("Truncated WAV");out.resize(len/2);for(size_t i=0;i<out.size();i++)out[i]=(int16_t)le(&b[i*2],2);}else f.seekg(len,std::ios::cur);if(len%2)f.seekg(1,std::ios::cur);}if(!fmt||out.size()<800)throw std::runtime_error("WAV too short or invalid");return out;}
struct Input { G711 a; G729 b; };
struct Corpus {
 std::vector<std::vector<Input>> encoded;
 std::vector<std::vector<PCM>> prepared_pcm;
 uint64_t fingerprint=14695981039346656037ULL;
};
static uint64_t mix(uint64_t h,uint8_t b){return (h^b)*1099511628211ULL;}
static Corpus corpus(const Config& c){
 constexpr int streams=12,frames=400;
 Corpus result;
 result.encoded.resize(streams);
 const bool prepare_pcm=c.pipeline=="codec"||c.pipeline=="channel";
 if(prepare_pcm)result.prepared_pcm.resize(streams);
 auto wav=c.audio=="wav"?read_wav(c.wav):std::vector<int16_t>{};
 std::ifstream frozen;
 if(!c.decode_input.empty()){
  frozen.open(c.decode_input,std::ios::binary);
  if(!frozen)throw std::runtime_error("Cannot open frozen G.729 decode input");
 }
 const size_t wav_frames=wav.size()/80;
 const bool pcma=c.law=="pcma";
 for(int s=0;s<streams;s++){
  const size_t start_a=c.wav_spread ? (s*wav_frames/streams)*80 : s*1433;
  const size_t start_b=c.wav_spread ? ((2*s+1)*wav_frames/(2*streams))*80 : s*2317+1901;
  auto enc=make_enc();
  result.encoded[s].resize(frames);
  if(prepare_pcm)result.prepared_pcm[s].resize(frames);
  for(int f=0;f<frames;f++){
   auto a=synthetic(s,f,c.seed),b=synthetic(s+17,f,c.seed);
   if(c.audio=="silence"){a.fill(0);b.fill(0);}
   if(!wav.empty())for(int i=0;i<80;i++){
    a[i]=wav[(start_a+f*80+i)%wav.size()];
    b[i]=wav[(start_b+f*80+i)%wav.size()];
   }
   auto& input=result.encoded[s][f];
   for(int i=0;i<80;i++){
    const auto code=pcma?alaw(a[i]):ulaw(a[i]);
    input.a[i]=code;
    result.fingerprint=mix(result.fingerprint,code);
    if(prepare_pcm)result.prepared_pcm[s][f][i]=pcma?unalaw(code):unulaw(code);
   }
   if(frozen.is_open()){
    if(!frozen.read(reinterpret_cast<char*>(input.b.data()),input.b.size()))
     throw std::runtime_error("Truncated frozen G.729 decode input");
   }else{
    uint8_t n=0;
    bcg729Encoder(enc.get(),b.data(),input.b.data(),&n);
    if(n!=10)throw std::runtime_error("Unexpected G729 frame length");
   }
   for(auto byte:input.b)result.fingerprint=mix(result.fingerprint,byte);
  }
 }
 if(frozen.is_open()&&frozen.peek()!=std::ifstream::traits_type::eof())
  throw std::runtime_error("Trailing bytes in frozen G.729 decode input");
 return result;
}

static void export_decode_input(const std::string& path,const Corpus& source){
 std::ofstream output(path,std::ios::binary);
 output.exceptions(std::ios::badbit|std::ios::failbit);
 for(const auto& stream:source.encoded)
  for(const auto& packet:stream)
   output.write(reinterpret_cast<const char*>(packet.b.data()),packet.b.size());
 output.close();
}
struct Channel {
 Enc enc;
 Dec dec;
 int stream,offset;
 uint64_t paced_hash=14695981039346656037ULL;
 PCM pcm{};
 G729 out729{};
 G711 out711{};
 explicit Channel(int i,bool codec=true):enc(codec?initBcg729EncoderChannel(0):nullptr,closeBcg729EncoderChannel),
  dec(codec?initBcg729DecoderChannel():nullptr,closeBcg729DecoderChannel),stream(i%12),offset((i*37)%400){}
};
#ifdef LAB_DECODER_PERSISTENT
struct DecodeGroup {
 std::vector<Channel*> channels;
 std::array<PCM,LUM_DECODE_BATCH_WIDTH> decoded;
 std::array<LumDecodeLane,LUM_DECODE_BATCH_WIDTH> lanes{};
 LumDecodeHistory history{};

 DecodeGroup(std::vector<Channel*>::const_iterator begin,std::vector<Channel*>::const_iterator end)
     :channels(begin,end){
  for(size_t i=0;i<channels.size();i++)
   lanes[i]={channels[i]->dec.get(),nullptr,decoded[i].data()};
 }
};
#endif
static unsigned engine_flags(const std::string& name){
 if(name=="avx2-pitch")return LUM_PITCH;
 if(name=="avx2-fixed")return LUM_FIXED;
 if(name=="avx2-adaptive")return LUM_ADAPTIVE;
 if(name=="avx2-combined"||name=="avx2-combined-multi"||name=="avx2-auto")return LUM_PITCH|LUM_FIXED|LUM_ADAPTIVE;
 return 0;
}
static int lpc_mode(const std::string& n){if(n=="avx2-single")return 1;if(n=="avx2-multi")return 8;if(n=="avx2-lpc-fast")return 2;if(n=="avx2-multi-fast"||n=="avx2-combined-multi")return 3;if(n=="avx2-auto")return 4;return 0;}
static bool is_multi(const std::string& n){return lpc_mode(n)==8||lpc_mode(n)==3||lpc_mode(n)==4||n=="avx2-soa";}
static bool valid_candidate(const std::string& n){
#ifdef LAB_STATIC_BACKEND
 return n==LAB_STATIC_BACKEND;
#else
 return n=="scalar"||lpc_mode(n)!=0||engine_flags(n)!=0||n=="avx2-soa";
#endif
}
static void encode_group(const std::vector<Channel*>& channels,int n,const Config&c){
 LUM_SCOPE(P_ENCODE);
#ifdef LAB_CANDIDATE
 int mode=lpc_mode(c.backend);
 if(mode){bcg729EncoderChannelContextStruct* ctx[16];const int16_t* in[16];uint8_t* out[16];uint8_t len[16]={};{LUM_SCOPE(P_PREP);for(int i=0;i<n;i++){ctx[i]=channels[i]->enc.get();in[i]=channels[i]->pcm.data();out[i]=channels[i]->out729.data();}}luminorBatchEncode(ctx,in,out,len,n,mode);for(int i=0;i<n;i++)if(len[i]!=10)throw std::runtime_error("G729 candidate frame length");return;}
#endif
 for(int i=0;i<n;i++){uint8_t len=0;bcg729Encoder(channels[i]->enc.get(),channels[i]->pcm.data(),channels[i]->out729.data(),&len);if(len!=10)throw std::runtime_error("G729 frame length");}
}
#ifdef LAB_CANDIDATE
struct SoaGroup {
 std::vector<Channel*> channels;
 LuminorSoaBatch batch{};

 SoaGroup(std::vector<Channel*>::const_iterator begin,std::vector<Channel*>::const_iterator end)
     :channels(begin,end){
  batch.count=static_cast<int>(channels.size());
  for(int i=0;i<batch.count;i++){
   batch.encoder[i]=channels[i]->enc.get();
   batch.input[i]=channels[i]->pcm.data();
   batch.output[i]=channels[i]->out729.data();
  }
  luminor_soa_init(&batch);
 }

 void encode(){
  LUM_SCOPE(P_ENCODE);
  uint8_t lengths[16];
  luminor_soa_encode(&batch,lengths);
  for(int i=0;i<batch.count;i++)if(lengths[i]!=10)throw std::runtime_error("G729 SoA frame length");
 }
};
#endif
// G.711 segment tables. The reference compander searches explicit PCM thresholds
// and uses the reconstruction level and step from each segment.
static int g711_selftest(){
 constexpr int a_edges[]={0,256,512,1024,2048,4096,8192,16384};
 constexpr int a_steps[]={16,16,32,64,128,256,512,1024};
 constexpr int u_edges[]={-4,124,380,892,1916,3964,8060,16252};
 constexpr int u_steps[]={8,16,32,64,128,256,512,1024};
 for(int code=0;code<256;code++){
  const int ai=(code^0x55)&127,ui=127-(code&127),as=ai/16,us=ui/16;
  const int sign=code>=128?1:-1;
  if(unalaw(code)!=sign*(a_edges[as]+a_steps[as]*(ai%16)+a_steps[as]/2)||
     unulaw(code)!=sign*(u_edges[us]+u_steps[us]*(ui%16)+u_steps[us]/2)){
   std::cerr<<"G.711 decoding mismatch at code "<<code<<"\n";
   return 1;
  }
 }
 for(int sample=-32768;sample<=32767;sample++){
  const bool negative=sample<0;
  const int magnitude=negative?-sample-1:sample;
  const int as=int(std::upper_bound(a_edges,a_edges+8,magnitude)-a_edges)-1;
  const int us=int(std::upper_bound(u_edges,u_edges+8,magnitude)-u_edges)-1;
  const int a=(as*16+(magnitude-a_edges[as])/a_steps[as])^(negative?0x55:0xd5);
  const int u=(us*16+std::min(15,(magnitude-u_edges[us])/u_steps[us]))^(negative?0x7f:0xff);
  if(alaw(sample)!=a||ulaw(sample)!=u){
   std::cerr<<"G.711 encoding mismatch at sample "<<sample<<"\n";
   return 1;
  }
 }
 std::cout<<"PASS G.711: 256 codes and 65536 PCM16 samples per law\n";
 return 0;
}
static int selftest(const std::string& mode){if(unalaw(0xd5)!=8||unalaw(0x55)!=-8||unulaw(0xff)!=0||alaw(0)!=0xd5||ulaw(0)!=0xff)return 1;
#ifdef LAB_CANDIDATE
 if(!valid_candidate(mode))return 1;if(mode!="scalar"&&!has_avx2())return 77;
#endif
 uint64_t hash=1469598103934665603ULL;
 for(int batch:{1,4,8,13,16}){std::vector<Channel> ref,trial;for(int j=0;j<batch;j++){ref.emplace_back(j);trial.emplace_back(j);}Config c;c.backend=mode;std::vector<Channel*> group;group.reserve(16);
#ifdef LAB_CANDIDATE
 std::unique_ptr<SoaGroup> soa;
 if(mode=="avx2-soa"){
  for(auto& channel:trial)group.push_back(&channel);
  soa=std::make_unique<SoaGroup>(group.begin(),group.end());
 }
#endif
 for(int f=0;f<140;f++){group.clear();luminor_set_flags(0);for(int j=0;j<batch;j++){auto pcm=synthetic(j,f,174);if(f%19==0)pcm.fill(0);if(f%29==0)for(int i=0;i<80;i++)pcm[i]=i%2?-32768:32767;ref[j].pcm=trial[j].pcm=pcm;uint8_t len=0;bcg729Encoder(ref[j].enc.get(),pcm.data(),ref[j].out729.data(),&len);if(len!=10)return 2;group.push_back(&trial[j]);}
 luminor_set_flags(engine_flags(mode));
#ifdef LAB_CANDIDATE
 if(soa)soa->encode();else
#endif
 encode_group(group,batch,c);
 luminor_set_flags(0);
 for(int j=0;j<batch;j++){if(ref[j].out729!=trial[j].out729){std::cerr<<"Bit mismatch mode="<<mode<<" batch="<<batch<<" frame="<<f<<" channel="<<j<<"\n";return 3;}PCM a,b;bcg729Decoder(ref[j].dec.get(),ref[j].out729.data(),10,0,0,0,a.data());bcg729Decoder(trial[j].dec.get(),trial[j].out729.data(),10,0,0,0,b.data());if(a!=b)return 4;for(auto v:a){hash=mix(hash,(uint8_t)v);hash=mix(hash,(uint8_t)(v>>8));}for(auto v:ref[j].out729)hash=mix(hash,v);}}}
 std::cout<<"PASS codec selftest hash="<<std::hex<<hash<<std::dec<<" mode="<<mode<<"\n";return 0;}
// 0.1 ms up to 100; 1 ms up to 1s; 10 ms up to 60s. Last bin is explicit overflow.
constexpr size_t HIST_BINS=7802;
using Hist=std::array<uint64_t,HIST_BINS>;
static size_t hist_bin(double ms){
 if(ms<=0)return 0;
 if(ms<100)return std::min<size_t>(999,ms*10);
 if(ms<1000)return 1000+static_cast<size_t>(ms-100);
 if(ms<60000)return std::min<size_t>(HIST_BINS-2,1900+static_cast<size_t>((ms-1000)/10));
 return HIST_BINS-1;
}
static double bin_ms(size_t i){if(i<1000)return i*.1;if(i<1900)return 100.0+i-1000;if(i<=7800)return 1000.0+(i-1900)*10;return 60000;}
static double quantile(const Hist&h,uint64_t total,double q){if(!total)return 0;uint64_t n=0;for(size_t i=0;i<h.size();i++){n+=h[i];if(n>=std::ceil(total*q))return bin_ms(i);}return 0;}
static double ms_between(Clock::time_point a,Clock::time_point b){return duration<double,std::milli>(b-a).count();}
struct WakeDelay {
 uint64_t phases=0;
 double max_ms=0;
 Hist histogram{};

 void observe(double ms){
  ++phases;
  max_ms=std::max(max_ms,ms);
  ++histogram[hist_bin(ms)];
 }
 void merge(const WakeDelay& other){
  phases+=other.phases;
  max_ms=std::max(max_ms,other.max_ms);
  for(size_t i=0;i<histogram.size();++i)histogram[i]+=other.histogram[i];
 }
};

struct WakeDiagnostics {
 uint64_t scheduled_phases=0,returned_late_phases=0;
 WakeDelay already_due,started_before_due;

 void observe(Clock::time_point due,Clock::time_point before_wait,Clock::time_point after_wait){
  if(before_wait>=due){
   already_due.observe(ms_between(due,before_wait));
  }else{
   returned_late_phases+=after_wait>due;
   started_before_due.observe(std::max(0.0,ms_between(due,after_wait)));
  }
 }
 uint64_t visited_phases() const {return already_due.phases+started_before_due.phases;}
 void merge(const WakeDiagnostics& other){
  scheduled_phases+=other.scheduled_phases;
  returned_late_phases+=other.returned_late_phases;
  already_due.merge(other.already_due);
  started_before_due.merge(other.started_before_due);
 }
};

static void write_wake_delay_fields(const WakeDelay& group){
 const auto percentile=[&](double fraction){
  return group.phases?std::to_string(quantile(group.histogram,group.phases,fraction)):std::string("null");
 };
 std::cout<<"\"phases\":"<<group.phases<<",\"p50_ms\":"<<percentile(.5)
          <<",\"p99_ms\":"<<percentile(.99)<<",\"p999_ms\":"<<percentile(.999)
          <<",\"max_ms\":"<<(group.phases?std::to_string(group.max_ms):"null")
          <<",\"overflow\":"<<group.histogram.back();
}

static void write_wake_diagnostics(const WakeDiagnostics& data){
 const auto visited=data.visited_phases();
 std::cout<<"{\"scheduled_phases\":"<<data.scheduled_phases<<",\"visited_phases\":"<<visited
          <<",\"unvisited_phases\":"<<data.scheduled_phases-visited<<",\"already_due\":{";
 write_wake_delay_fields(data.already_due);
 std::cout<<"},\"started_before_due\":{\"returned_late_phases\":"<<data.returned_late_phases
          <<",\"returned_on_time_phases\":"<<data.started_before_due.phases-data.returned_late_phases<<",";
 write_wake_delay_fields(data.started_before_due);
 std::cout<<"}}";
}

struct Stats {
 uint64_t enc=0,dec=0,packets=0,late=0,expected=0,batches=0,lanes=0,hash=0,wakes=0,
          drain_packets=0,timer_fallbacks=0;
 double cpu=0,max_ms=0;
 bool pinned=false;
 int worker_phase_offset_us=0;
 std::string selected_cpu;
 Clock::time_point first_group{},last_completion{};
 Hist hist{},queue_hist{},service_hist{},wake_hist{};
 std::unique_ptr<WakeDiagnostics> wake_diagnostics;
 std::array<uint64_t,17> batch_hist{};
#ifdef LAB_DECODER_BATCH
 std::array<uint64_t,LUM_DECODE_BATCH_WIDTH+1> decoder_batch_hist{},decoder_planned_batch_hist{};
#endif
#ifdef LAB_DECODER_PERSISTENT
 uint64_t decoder_cached_history_hits=0;
#endif
 LumProfile profile{};
};
struct alignas(64) Live {std::atomic<uint64_t> frames{0},packets{0},late{0};};
static uint64_t due_before(int64_t t,int phase,int ptime){return t>phase?(t-phase+ptime-1)/ptime:0;}
// Chunk the clock checks for the codec control. One persistent state per direction and worker.
static void codec_control(const Config& c,const Corpus& d,int id,Clock::time_point start,
                          Stats& st,const std::atomic<bool>& failed){
 const auto measured=start+seconds(c.warmup),end=measured+seconds(c.seconds);
 const auto stream_id=(c.channel_offset+id*c.channel_stride)%d.encoded.size();
 const auto& stream=d.encoded[stream_id];
 auto enc=make_enc();
 auto dec=make_dec();
 const bool forward=c.direction!="decode",reverse=c.direction!="encode";
 const bool g711=c.pipeline=="g711";
 const auto decode711=c.law=="pcma"?unalaw:unulaw;
 const auto encode711=c.law=="pcma"?alaw:ulaw;
 size_t frame=0;
 uint8_t last=0;
 auto chunk=[&](){
  for(int i=0;i<32;i++){
   const auto& input=stream[frame];
   if(forward){
    PCM pcm;
    if(g711)for(size_t j=0;j<pcm.size();j++)pcm[j]=decode711(input.a[j]);
    G729 output;
    uint8_t len=0;
    bcg729Encoder(enc.get(),g711?pcm.data():d.prepared_pcm[stream_id][frame].data(),output.data(),&len);
    if(len!=output.size())throw std::runtime_error("G729 frame length");
    asm volatile("" : : "m"(output));
    last=output[0];
   }
   if(reverse){
    PCM pcm;
    bcg729Decoder(dec.get(),input.b.data(),input.b.size(),0,0,0,pcm.data());
    asm volatile("" : : "m"(pcm));
    if(g711){
     G711 output;
     for(size_t j=0;j<output.size();j++)output[j]=encode711(pcm[j]);
     // Keep the complete output live without adding a per-sample checksum.
     asm volatile("" : : "m"(output) : "memory");
     last^=output[0];
    }
   }
   if(++frame==stream.size())frame=0;
  }
 };
 wait_until(start);
 while(!failed.load(std::memory_order_relaxed)&&Clock::now()<measured)chunk();
 const double cpu0=cpu_seconds();
 st.first_group=Clock::now();
 uint64_t frames=0;
 while(!failed.load(std::memory_order_relaxed)&&Clock::now()<end){
  chunk();
  frames+=32;
  st.last_completion=Clock::now();
 }
 st.cpu=cpu_seconds()-cpu0;
 st.enc=forward?frames:0;
 st.dec=reverse?frames:0;
 if(c.checksum)st.hash=last;
}
static void worker(int id,const Config&c,const Corpus&shared_corpus,const std::vector<cpu::LogicalCpu>& cpus,const Clock::time_point&shared_start,Stats&st,Live&live,std::atomic<int>&ready,std::atomic<bool>&go,std::atomic<bool>&failed){try{
 if(!cpus.empty()){
  const auto& target=cpus.at(id);
  st.pinned=cpu::pin_current_thread(target);
  if(st.pinned)st.selected_cpu=cpu::cpu_id(target);
 }
 const Corpus private_copy=c.private_corpus?shared_corpus:Corpus{};
 const auto& d=c.private_corpus?private_copy:shared_corpus;
 if(c.diagnose_wake)st.wake_diagnostics=std::make_unique<WakeDiagnostics>();
 if(c.pipeline=="codec"||c.pipeline=="g711"){
  luminor_set_flags(engine_flags(c.backend));
  ready++;while(!go.load())std::this_thread::yield();
  codec_control(c,d,id,shared_start,st,failed);
  return;
 }
 std::vector<Channel> ch;
 const bool scheduler=c.pipeline=="scheduler";
 for(int i=id;i<c.calls;i+=c.workers)ch.emplace_back(c.channel_offset+i*c.channel_stride,!scheduler);
 int phases=c.mode=="realtime"&&c.traffic=="staggered"?c.ptime:1;
 if(c.spread_worker_phases)st.worker_phase_offset_us=1000*id/c.workers;
 const auto phase_offset=microseconds(st.worker_phase_offset_us);
 std::vector<std::vector<Channel*>> buckets(phases);for(size_t i=0;i<ch.size();i++)buckets[i%phases].push_back(&ch[i]);
 std::vector<Channel*> group;group.reserve(16);int bs=is_multi(c.backend)?c.batch:1;
 bool rt=c.mode=="realtime",forward=c.direction!="decode",reverse=c.direction!="encode";
#ifdef LAB_DECODER_BATCH
 if(reverse&&!scheduler)bs=std::min(c.batch, static_cast<int>(LUM_DECODE_BATCH_WIDTH));
#endif
#ifdef LAB_DECODER_PERSISTENT
 std::vector<std::vector<DecodeGroup>> decode_groups(phases);
 if(reverse&&!scheduler){
  for(int phase=0;phase<phases;phase++){
   const auto& bucket=buckets[phase];
   auto& groups=decode_groups[phase];
   // Each group's lane output pointers refer to storage in the group itself.
   groups.reserve((bucket.size()+bs-1)/bs);
   for(size_t off=0;off<bucket.size();off+=bs)
    groups.emplace_back(bucket.begin()+off,bucket.begin()+std::min(bucket.size(),off+bs));
  }
 }
#endif
#ifdef LAB_CANDIDATE
 const bool use_soa=c.backend=="avx2-soa"&&forward&&!scheduler;
 std::vector<std::vector<SoaGroup>> soa_groups;
 if(use_soa){
  soa_groups.resize(phases);
  for(int phase=0;phase<phases;phase++){
   const auto& bucket=buckets[phase];
   soa_groups[phase].reserve((bucket.size()+bs-1)/bs);
   for(size_t off=0;off<bucket.size();off+=bs)
    soa_groups[phase].emplace_back(bucket.begin()+off,bucket.begin()+std::min(bucket.size(),off+bs));
  }
 }
#endif
 auto decode711=c.law=="pcma"?unalaw:unulaw;auto encode711=c.law=="pcma"?alaw:ulaw;
 luminor_set_flags(engine_flags(c.backend));lum_profile_reset();ready++;while(!go.load())std::this_thread::yield();
 const auto start=shared_start,measured=start+seconds(c.warmup),end=measured+seconds(c.seconds),drain=end+milliseconds(c.ptime);
 auto spin_window=microseconds(100);
 auto wait=[&](Clock::time_point due,bool record){
  if(c.timer=="sleep"){
   std::this_thread::sleep_until(due);
  }else if(c.timer=="busy"){
   spin_until(due);
  }else if(c.timer=="hybrid"||c.timer=="adaptive"){
   const auto sleep_deadline=due-spin_window;
   if(Clock::now()<sleep_deadline){
    if(!wait_until(sleep_deadline)){
     if(record)st.timer_fallbacks++;
    }else if(c.timer=="adaptive"){
     const auto overshoot=duration_cast<microseconds>(Clock::now()-sleep_deadline);
     const auto target=std::clamp(overshoot+microseconds(20),microseconds(20),microseconds(250));
     spin_window=(spin_window*3+target)/4;
    }
   }
   spin_until(due);
  }else if(!wait_until(due)&&record){
   st.timer_fallbacks++;
  }
 };
 wait_until(start);
 bool counting=false;double cpu0=0;uint64_t tick=0;
 auto begin_measure=[&](){if(!counting){counting=true;cpu0=cpu_seconds();}};
 if(!c.warmup)begin_measure();
 bool finished=false;
 uint32_t synthetic_work=static_cast<uint32_t>(id)+1;
 while(!failed.load()&&!finished){
  if(Clock::now()>=(rt?drain:end))break;
  for(int phase=0;phase<phases;phase++){
   auto due=rt?start+milliseconds(tick*c.ptime+phase)+phase_offset:Clock::now();auto&bucket=buckets[phase];
   if(rt&&due>=end){finished=true;break;}if(bucket.empty())continue;
   if(rt){bool scheduled_measure=due>=measured;
#ifdef LAB_PROFILE
    lum_profile_enable(scheduled_measure);
#endif
    if(scheduled_measure&&!counting){wait_until(measured);begin_measure();}
    const bool diagnose=scheduled_measure&&c.diagnose_wake;
    const auto before_wait=diagnose?Clock::now():Clock::time_point{};
    {LUM_SCOPE(P_SCHED_WAIT);wait(due,scheduled_measure);}
    if(scheduled_measure&&(c.telemetry||diagnose)){
     const auto after_wait=Clock::now();
     if(c.telemetry){
      const double wake=std::max(0.0,ms_between(due,after_wait));
      st.wake_hist[hist_bin(wake)]++;
      st.wakes++;
     }
     if(diagnose)st.wake_diagnostics->observe(due,before_wait,after_wait);
    }
   }
   for(size_t off=0;off<bucket.size();off+=bs){
    auto group_start=Clock::now();if(group_start>=(rt?drain:end)){finished=true;break;}
    bool record=rt?due>=measured:group_start>=measured;if(record)begin_measure();
#ifdef LAB_PROFILE
    lum_profile_enable(record);
#endif
    if(!rt)due=group_start;int n=(int)std::min<size_t>(bs,bucket.size()-off);
#ifdef LAB_CANDIDATE
    SoaGroup* soa=use_soa?&soa_groups[phase][off/bs]:nullptr;
    if(!soa)
#elif defined(LAB_DECODER_PERSISTENT)
    DecodeGroup* persistent=reverse&&!scheduler?&decode_groups[phase][off/bs]:nullptr;
    if(!persistent)
#endif
    {LUM_SCOPE(P_SCHED);group.clear();for(int i=0;i<n;i++)group.push_back(bucket[off+i]);}
#ifdef LAB_CANDIDATE
    const auto& channels=soa?soa->channels:group;
#elif defined(LAB_DECODER_PERSISTENT)
    const auto& channels=persistent?persistent->channels:group;
#else
    const auto& channels=group;
#endif
    for(int f=0;f<c.ptime/10;f++){
     if(scheduler){
      for(int operation=0;operation<c.scheduler_work*n*(forward+reverse);operation++){
       synthetic_work^=synthetic_work<<13;
       synthetic_work^=synthetic_work>>17;
       synthetic_work^=synthetic_work<<5;
      }
      asm volatile("" : : "r"(synthetic_work));
     }else{
      for(auto*x:channels){
       const auto&a=d.encoded[x->stream][x->offset];
       if(forward){
        if(c.pipeline=="full"){LUM_SCOPE(P_G711_IN);for(int k=0;k<80;k++)x->pcm[k]=decode711(a.a[k]);}
        else x->pcm=d.prepared_pcm[x->stream][x->offset];
       }
#ifndef LAB_DECODER_BATCH
       if(reverse){
        PCM pcm;
        {LUM_SCOPE(P_DECODE);bcg729Decoder(x->dec.get(),a.b.data(),10,0,0,0,pcm.data());}
        if(c.pipeline=="full"){LUM_SCOPE(P_G711_OUT);for(int k=0;k<80;k++)x->out711[k]=encode711(pcm[k]);}
        else x->out711[0]=static_cast<uint8_t>(pcm[0]);
       }
#endif
      }
#ifdef LAB_DECODER_BATCH
      if(reverse){
#ifdef LAB_DECODER_PERSISTENT
       for(int i=0;i<n;i++){
        const auto*channel=channels[i];
        persistent->lanes[i].payload=d.encoded[channel->stream][channel->offset].b.data();
       }
       const int hit=lum_decode_active_batch_cached(persistent->lanes.data(),n,&persistent->history);
       if(record)st.decoder_cached_history_hits+=hit;
       const auto& decoded=persistent->decoded;
#else
       std::array<PCM, LUM_DECODE_BATCH_WIDTH> decoded;
       std::array<LumDecodeLane, LUM_DECODE_BATCH_WIDTH> lanes;
       for(int i=0;i<n;i++){
        auto*channel=channels[i];
        const auto& input=d.encoded[channel->stream][channel->offset];
        lanes[i]={channel->dec.get(),input.b.data(),decoded[i].data()};
       }
       lum_decode_active_batch(lanes.data(),n);
#endif
       if(record)++st.decoder_batch_hist[n];
       if(c.pipeline=="full"){
        LUM_SCOPE(P_G711_OUT);
        for(int i=0;i<n;i++)
         for(int k=0;k<80;k++)channels[i]->out711[k]=encode711(decoded[i][k]);
       }else{
        for(int i=0;i<n;i++)channels[i]->out711[0]=static_cast<uint8_t>(decoded[i][0]);
       }
      }
#endif
      if(forward){
#ifdef LAB_CANDIDATE
       if(soa)soa->encode();else
#endif
       encode_group(channels,n,c);
      }
      for(auto*x:channels){
       x->offset=(x->offset+1)%400;
       if(record&&c.checksum){
        auto& hash=rt?x->paced_hash:st.hash;
        if(forward)hash=mix(hash,x->out729[0]);
        if(reverse)hash=mix(hash,x->out711[0]);
       }
      }
     }
     if(record){if(forward){st.enc+=n;st.batches++;st.lanes+=n;st.batch_hist[n]++;}if(reverse)st.dec+=n;}
    }
    if(record){
     const auto done=Clock::now();
     const int count=n*(forward+reverse);
     const double ms=ms_between(due,done);
     if(!st.packets)st.first_group=group_start;
     st.last_completion=done;
     st.packets+=count;
     if(done>end)st.drain_packets+=count;
     if(rt&&done>due+milliseconds(c.ptime))st.late+=count;
     if(c.telemetry){
      st.max_ms=std::max(st.max_ms,ms);
      st.hist[hist_bin(ms)]+=count;
      st.queue_hist[hist_bin(std::max(0.0,ms_between(due,group_start)))]+=count;
      st.service_hist[hist_bin(ms_between(group_start,done))]+=count;
     }
    }
   }
   // publish aggregated counters once per phase, not per batch/frame
   if(c.telemetry&&tick%64==0){
    live.frames.store(st.enc+st.dec,std::memory_order_relaxed);
    live.packets.store(st.packets,std::memory_order_relaxed);
    live.late.store(st.late,std::memory_order_relaxed);
   }
   if(finished)break;
  }tick++;
 }
 if(counting)st.cpu=cpu_seconds()-cpu0;
 // Canonical channel order keeps the paced checksum independent of batch width.
 if(rt&&c.checksum&&!scheduler){
  for(const auto& channel:ch)
   for(unsigned shift=0;shift<64;shift+=8)
    st.hash=mix(st.hash,static_cast<uint8_t>(channel.paced_hash>>shift));
 }
#ifdef LAB_PROFILE
 lum_profile_enable(0);lum_profile_get(&st.profile);
#endif
 if(rt)for(int ph=0;ph<phases;ph++){
  const auto channels=buckets[ph].size();
  const auto packets=due_before((c.warmup+c.seconds)*1000,ph,c.ptime)-due_before(c.warmup*1000,ph,c.ptime);
  st.expected+=channels*packets*(forward+reverse);
  if(st.wake_diagnostics&&channels)st.wake_diagnostics->scheduled_phases+=packets;
#ifdef LAB_DECODER_BATCH
  if(reverse&&!scheduler){
   // Each codec frame in a scheduled packet uses the same per-phase groups.
   const auto frames=packets*(c.ptime/10);
   st.decoder_planned_batch_hist[bs]+=frames*(channels/bs);
   if(const auto tail=channels%bs)st.decoder_planned_batch_hist[tail]+=frames;
  }
#endif
 }
 }catch(const std::exception&e){std::cerr<<e.what()<<"\n";failed=true;ready++;}}

static Config parse(int argc,char**argv){
 Config c;
 for(int i=1;i<argc;i+=2){
  if(i+1>=argc)throw std::runtime_error("Missing argument");
  const std::string k=argv[i],v=argv[i+1];
  auto flag=[&](){
   if(v!="0"&&v!="1")throw std::runtime_error("Expected 0 or 1 for "+k);
   return v=="1";
  };
  if(k=="--calls")c.calls=stoi(v);
  else if(k=="--workers")c.workers=stoi(v);
  else if(k=="--seconds")c.seconds=stoi(v);
  else if(k=="--warmup")c.warmup=stoi(v);
  else if(k=="--ptime")c.ptime=stoi(v);
  else if(k=="--batch")c.batch=stoi(v);
  else if(k=="--seed")c.seed=stoi(v);
  else if(k=="--backend")c.backend=v;
  else if(k=="--mode")c.mode=v;
  else if(k=="--law")c.law=v;
  else if(k=="--traffic")c.traffic=v;
  else if(k=="--audio")c.audio=v;
  else if(k=="--wav")c.wav=v;
  else if(k=="--decode-input")c.decode_input=v;
  else if(k=="--export-decode-input")c.export_decode_input=v;
  else if(k=="--wav-spread")c.wav_spread=flag();
  else if(k=="--spread-worker-phases")c.spread_worker_phases=flag();
  else if(k=="--direction")c.direction=v;
  else if(k=="--affinity")c.affinity=v=="1"?"logical":v=="0"?"none":v;
  else if(k=="--cpus")c.cpus=v;
  else if(k=="--numa")c.numa=stoi(v);
  else if(k=="--pipeline")c.pipeline=v;
  else if(k=="--timer")c.timer=v;
  else if(k=="--scheduler-work")c.scheduler_work=stoi(v);
  else if(k=="--channel-offset")c.channel_offset=stoi(v);
  else if(k=="--channel-stride")c.channel_stride=stoi(v);
  else if(k=="--sync-start-ns")c.sync_start_ns=stoll(v);
  else if(k=="--private-corpus")c.private_corpus=flag();
  else if(k=="--telemetry")c.telemetry=flag();
  else if(k=="--diagnose-wake")c.diagnose_wake=flag();
  else if(k=="--checksum")c.checksum=flag();
  else throw std::runtime_error("Unknown argument: "+k);
 }
 if(c.calls<1||c.calls>20000||c.workers<1||c.workers>64||c.workers>c.calls||
    c.seconds<1||c.seconds>3600||c.warmup<0||c.warmup>120||
    (c.ptime!=10&&c.ptime!=20&&c.ptime!=30&&c.ptime!=40)||c.batch<1||c.batch>16||
    (c.mode!="realtime"&&c.mode!="throughput")||(c.law!="pcma"&&c.law!="pcmu")||
    (c.traffic!="staggered"&&c.traffic!="aligned")||
    (c.audio!="synthetic"&&c.audio!="silence"&&c.audio!="wav")||(c.wav_spread&&c.audio!="wav")||
    (c.direction!="both"&&c.direction!="encode"&&c.direction!="decode")||
    c.scheduler_work<0||c.scheduler_work>100000||c.channel_offset<0||c.channel_offset>20000||
    c.channel_stride<1||c.channel_stride>64||c.sync_start_ns<0||
    (c.pipeline!="full"&&c.pipeline!="channel"&&c.pipeline!="codec"&&
     c.pipeline!="g711"&&c.pipeline!="scheduler")||
    (c.timer!="native"&&c.timer!="sleep"&&c.timer!="hybrid"&&c.timer!="adaptive"&&c.timer!="busy"))
  throw std::runtime_error("Invalid configuration");
 if(c.pipeline=="codec"||c.pipeline=="g711"){
  if(c.mode!="throughput"||lpc_mode(c.backend)!=0||c.backend=="avx2-soa")
   throw std::runtime_error("Codec control requires throughput and a single-channel backend");
#ifdef LAB_PROFILE
  throw std::runtime_error("Codec control requires an uninstrumented binary");
#endif
 }
 if((!c.decode_input.empty()||!c.export_decode_input.empty())&&c.pipeline=="scheduler")
  throw std::runtime_error("Scheduler-only runs do not consume a codec corpus");
 if(!c.decode_input.empty()&&!c.export_decode_input.empty())
  throw std::runtime_error("Choose either import or export of frozen decode input");
 if(c.spread_worker_phases&&(c.mode!="realtime"||c.traffic!="staggered"))
  throw std::runtime_error("Worker phases require staggered realtime traffic");
 if(c.diagnose_wake&&c.mode!="realtime")
  throw std::runtime_error("Wake diagnostics require realtime mode");
 return c;
}

static void write_result(const Config& c,const std::vector<Stats>& stats,Clock::time_point measured,uint64_t fingerprint){
 Stats s;
 if(c.diagnose_wake)s.wake_diagnostics=std::make_unique<WakeDiagnostics>();
 for(const auto& x:stats){
  s.enc+=x.enc;s.dec+=x.dec;s.packets+=x.packets;s.late+=x.late;s.expected+=x.expected;
  s.batches+=x.batches;s.lanes+=x.lanes;s.cpu+=x.cpu;s.hash^=x.hash;
#ifdef LAB_DECODER_BATCH
  for(size_t i=1;i<s.decoder_batch_hist.size();i++){
   s.decoder_batch_hist[i]+=x.decoder_batch_hist[i];
   s.decoder_planned_batch_hist[i]+=x.decoder_planned_batch_hist[i];
  }
#endif
#ifdef LAB_DECODER_PERSISTENT
  s.decoder_cached_history_hits+=x.decoder_cached_history_hits;
#endif
  s.drain_packets+=x.drain_packets;s.max_ms=std::max(s.max_ms,x.max_ms);s.wakes+=x.wakes;
  s.timer_fallbacks+=x.timer_fallbacks;
  if(x.wake_diagnostics){
   const auto& data=*x.wake_diagnostics;
   if(data.visited_phases()>data.scheduled_phases||(c.telemetry&&data.visited_phases()!=x.wakes))
    throw std::runtime_error("Wake diagnostic phase accounting is inconsistent");
   s.wake_diagnostics->merge(data);
  }
  s.last_completion=std::max(s.last_completion,x.last_completion);
  for(size_t i=0;i<s.hist.size();i++){
   s.hist[i]+=x.hist[i];s.queue_hist[i]+=x.queue_hist[i];
   s.service_hist[i]+=x.service_hist[i];s.wake_hist[i]+=x.wake_hist[i];
  }
  for(size_t i=0;i<s.batch_hist.size();i++)s.batch_hist[i]+=x.batch_hist[i];
  for(int i=0;i<P_COUNT;i++){
   s.profile.ns[i]+=x.profile.ns[i];s.profile.calls[i]+=x.profile.calls[i];
   s.profile.inclusive_ns[i]+=x.profile.inclusive_ns[i];
  }
 }
 const auto completed=std::max(measured+seconds(c.seconds),s.last_completion);
 const double elapsed=duration<double>(completed-measured).count();
 const uint64_t frames=s.enc+s.dec;
 const bool scheduler=c.pipeline=="scheduler";
 const uint64_t missing=s.expected>s.packets?s.expected-s.packets:0;
#ifdef LAB_DECODER_BATCH
 uint64_t decoder_batches=0;
 for(const auto count:s.decoder_batch_hist)decoder_batches+=count;
 const auto decoder_full_batches=s.decoder_batch_hist[LUM_DECODE_BATCH_WIDTH];
 const bool decoder_simd_available=lum_decode_batch_has_avx2();
 unsigned decoder_simd_min_width=0;
 uint64_t decoder_simd_batches=0,decoder_simd_frames=0;
 for(unsigned width=1;width<=LUM_DECODE_BATCH_WIDTH;width++){
  if(!lum_decode_batch_uses_simd(width))continue;
  if(!decoder_simd_min_width)decoder_simd_min_width=width;
  decoder_simd_batches+=s.decoder_batch_hist[width];
  decoder_simd_frames+=width*s.decoder_batch_hist[width];
 }
 const auto write_batch_hist=[](const auto& hist){
  std::cout<<"[";
  for(size_t i=0;i<hist.size();i++){
   if(i)std::cout<<",";
   std::cout<<hist[i];
  }
  std::cout<<"]";
 };
#endif
 const auto latency=[&](const Hist& hist,uint64_t count,double fraction){
  return c.telemetry&&count?std::to_string(quantile(hist,count,fraction)):std::string("null");
 };
 std::cout<<std::setprecision(12)
  <<"{\"type\":\"result\",\"metrics_schema\":3,\"pipeline\":\""<<c.pipeline<<"\""
  <<",\"encodes\":"<<(scheduler?0:s.enc)<<",\"decodes\":"<<(scheduler?0:s.dec)
  <<",\"frames\":"<<(scheduler?0:frames)<<",\"simulated_frames\":"<<(scheduler?frames:0)
  <<",\"scheduler_work\":"<<c.scheduler_work
  <<",\"timer\":\""<<c.timer<<"\",\"timer_fallbacks\":"<<s.timer_fallbacks
  <<",\"packets\":"<<s.packets<<",\"expected_packets\":"<<s.expected
  <<",\"late\":"<<s.late<<",\"missing\":"<<missing<<",\"missing_frames\":"<<missing*(c.ptime/10)
  <<",\"drain_packets\":"<<s.drain_packets<<",\"cpu_seconds\":"<<s.cpu
  <<",\"cpu_percent_workers\":"<<100*s.cpu/(c.workers*elapsed)
  <<",\"fps\":"<<(scheduler?0:frames/elapsed)<<",\"simulated_fps\":"<<(scheduler?frames/elapsed:0)
  <<",\"equivalent_calls\":"<<(scheduler?0:frames/(c.direction=="both"?200.0:100.0)/elapsed)
  <<",\"cpu_us_per_frame\":"<<(frames&&!scheduler?1e6*s.cpu/frames:0)
  <<",\"p50_ms\":"<<latency(s.hist,s.packets,.5)<<",\"p95_ms\":"<<latency(s.hist,s.packets,.95)
  <<",\"p99_ms\":"<<latency(s.hist,s.packets,.99)<<",\"p999_ms\":"<<latency(s.hist,s.packets,.999)
  <<",\"queue_p99_ms\":"<<latency(s.queue_hist,s.packets,.99)
  <<",\"service_p99_ms\":"<<latency(s.service_hist,s.packets,.99)
  <<",\"wake_p99_ms\":"<<latency(s.wake_hist,s.wakes,.99)
  <<",\"latency_overflow\":"<<s.hist.back()<<",\"measurement_wall_seconds\":"<<elapsed
  <<",\"admission_seconds\":"<<c.seconds<<",\"max_ms\":"<<(c.telemetry&&s.packets?std::to_string(s.max_ms):"null")
  <<",\"measurement_start_ns\":"<<monotonic_ns(measured)
  <<",\"measurement_end_ns\":"<<monotonic_ns(completed)
  <<",\"batch_mean\":"<<(s.batches?double(s.lanes)/s.batches:0)
#ifdef LAB_DECODER_BATCH
  <<",\"decoder_batches\":"<<decoder_batches<<",\"decoder_full_batches\":"<<decoder_full_batches
  <<",\"decoder_simd_available\":"<<(decoder_simd_available?"true":"false")
  <<",\"decoder_simd_batches\":"<<decoder_simd_batches
  <<",\"decoder_simd_frames\":"<<decoder_simd_frames
  <<",\"decoder_simd_min_width\":"<<decoder_simd_min_width
  <<",\"decoder_scalar_batches\":"<<decoder_batches-decoder_simd_batches
#endif
#ifdef LAB_DECODER_PERSISTENT
  <<",\"decoder_cached_history_hits\":"<<s.decoder_cached_history_hits
#endif
  ;
#ifdef LAB_DECODER_BATCH
 std::cout<<",\"decoder_batch_hist\":";
 write_batch_hist(s.decoder_batch_hist);
 std::cout<<",\"decoder_planned_batch_hist\":";
 if(c.mode=="realtime")write_batch_hist(s.decoder_planned_batch_hist);else std::cout<<"null";
#endif
 std::cout<<",\"checksum\":";
 if(c.checksum&&!scheduler)std::cout<<"\""<<std::hex<<s.hash<<std::dec<<"\"";
 else std::cout<<"null";
 std::cout<<",\"corpus_fnv1a64\":";
 if(scheduler)std::cout<<"null";else std::cout<<"\"" <<std::hex<<fingerprint<<std::dec<<"\"";
 if(s.wake_diagnostics){
  std::cout<<",\"wake_diagnostics\":";
  write_wake_diagnostics(*s.wake_diagnostics);
 }
 std::cout<<",\"workers\":[";
 for(size_t i=0;i<stats.size();i++){
  if(i)std::cout<<",";
  const auto& x=stats[i];
  std::cout<<"{\"id\":"<<i<<",\"cpu_percent\":"<<100*x.cpu/elapsed
   <<",\"frames\":"<<(scheduler?0:x.enc+x.dec)<<",\"pinned\":"<<(x.pinned?"true":"false")
   <<",\"first_group_ns\":"<<monotonic_ns(x.first_group)
   <<",\"last_completion_ns\":"<<monotonic_ns(x.last_completion)
   <<",\"worker_phase_offset_us\":"<<x.worker_phase_offset_us
   <<",\"cpu_id\":";
  if(x.pinned)std::cout<<"\""<<x.selected_cpu<<"\"";else std::cout<<"null";
  if(x.wake_diagnostics){
   std::cout<<",\"wake_diagnostics\":";
   write_wake_diagnostics(*x.wake_diagnostics);
  }
  std::cout<<"}";
 }
 std::cout<<"],\"batch_hist\":[";
 for(size_t i=0;i<s.batch_hist.size();i++){
  if(i)std::cout<<",";
  std::cout<<s.batch_hist[i];
 }
 std::cout<<"],\"profile\":[";
#ifdef LAB_PROFILE
 bool first=true;
 for(int i=0;i<P_COUNT;i++)if(s.profile.calls[i]){
  if(!first)std::cout<<",";
  first=false;
  std::cout<<"{\"name\":\""<<lum_profile_names[i]<<"\",\"ns\":"<<s.profile.ns[i]
           <<",\"inclusive_ns\":"<<s.profile.inclusive_ns[i]<<",\"calls\":"<<s.profile.calls[i]<<"}";
 }
#endif
 std::cout<<"]}"<<std::endl;
}

int main(int argc,char**argv){
 try{
  if(argc==2&&std::string(argv[1])=="--clock-ns"){std::cout<<monotonic_ns(Clock::now())<<"\n";return 0;}
  if(argc==2&&std::string(argv[1])=="--selftest-g711")return g711_selftest();
  if(argc==2&&std::string(argv[1])=="--selftest")return selftest(
#if defined(LAB_STATIC_BACKEND)
   LAB_STATIC_BACKEND
#elif defined(LAB_CANDIDATE)
   "avx2-multi"
#else
   "baseline"
#endif
  );
  if(argc==3&&std::string(argv[1])=="--selftest-mode")return selftest(argv[2]);
  if(argc==2&&std::string(argv[1])=="--info"){
   cpu::write_json(std::cout,cpu::discover());
   std::cout<<"\n";
   return 0;
  }
  auto c=parse(argc,argv);
#ifdef LAB_CANDIDATE
  if(!valid_candidate(c.backend))throw std::runtime_error("Invalid candidate backend");
  if(c.backend!="scalar"&&!has_avx2())throw std::runtime_error("AVX2 unavailable");
#else
  if(c.backend!="baseline")throw std::runtime_error("Baseline executable only");
#endif
  const auto cpus=c.affinity=="none"?std::vector<cpu::LogicalCpu>{}:
                  cpu::select(cpu::discover(),c.affinity,c.cpus,c.numa);
  if(c.affinity!="none"&&cpus.size()<static_cast<size_t>(c.workers))
   throw std::runtime_error("Affinity policy provides fewer CPUs than workers");
  std::cout<<"{\"type\":\"phase\",\"message\":\"Preparando corpus e contextos fora da medicao\"}"<<std::endl;
  auto d=c.pipeline=="scheduler"?Corpus{}:corpus(c);
  if(!c.export_decode_input.empty()){
   export_decode_input(c.export_decode_input,d);
   return 0;
  }
  std::vector<Stats> stats(c.workers);
  std::vector<Live> lives(c.workers);
  std::vector<std::thread> threads;
  std::atomic<int> ready{0};
  std::atomic<bool> go{false},failed{false};
  Clock::time_point start;
  try{
   for(int i=0;i<c.workers;i++)
    threads.emplace_back(worker,i,std::cref(c),std::cref(d),std::cref(cpus),
     std::cref(start),std::ref(stats[i]),std::ref(lives[i]),std::ref(ready),std::ref(go),std::ref(failed));
  }catch(...){
   start=Clock::now();failed=true;go=true;
   for(auto& t:threads)t.join();
   throw;
  }
  while(ready<c.workers&&!failed)std::this_thread::sleep_for(milliseconds(2));
  const auto ready_at=Clock::now();
  start=ready_at+milliseconds(50);
  if(c.sync_start_ns){
   const int64_t lead=c.sync_start_ns-monotonic_ns(ready_at);
   if(lead<duration_cast<nanoseconds>(milliseconds(10)).count()||
      lead>duration_cast<nanoseconds>(seconds(10)).count()){
    failed=true;go=true;
    for(auto& t:threads)t.join();
    throw std::runtime_error("Synchronized start must be 10 ms to 10 s after worker preparation");
   }
   start=ready_at+duration_cast<Clock::duration>(nanoseconds(lead));
  }
  const auto measured=start+seconds(c.warmup);
  go=true;
  if(c.telemetry&&c.pipeline!="codec"&&c.pipeline!="g711"){
   uint64_t previous=0;
   auto last=measured;
   while(!failed&&Clock::now()<measured+seconds(c.seconds)){
    std::this_thread::sleep_for(milliseconds(500));
    const auto now=Clock::now();
    if(now<=last)continue;
    uint64_t frames=0,packets=0,late=0;
    for(const auto& x:lives){frames+=x.frames.load();packets+=x.packets.load();late+=x.late.load();}
    std::cout<<"{\"type\":\"progress\",\"elapsed\":"<<duration<double>(now-measured).count()
             <<",\"frames\":"<<frames<<",\"fps\":"<<(frames-previous)/duration<double>(now-last).count()
             <<",\"packets\":"<<packets<<",\"late\":"<<late<<"}"<<std::endl;
    previous=frames;last=now;
   }
  }
  for(auto& t:threads)t.join();
  if(failed)throw std::runtime_error("Worker failed");
  if(c.affinity!="none"&&std::any_of(stats.begin(),stats.end(),[](const Stats& s){return !s.pinned;}))
   throw std::runtime_error("Requested worker affinity could not be applied");
  write_result(c,stats,measured,d.fingerprint);
  return 0;
 }catch(const std::exception&e){std::cerr<<e.what()<<"\n";return 1;}
}
