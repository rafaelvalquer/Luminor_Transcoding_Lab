extern "C" {
#include <bcg729/encoder.h>
#include <bcg729/decoder.h>
}
#include "luminor_runtime.h"
#include "cpu.hpp"
#include <algorithm>
#include <array>
#include <atomic>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <fstream>
#include <iostream>
#include <memory>
#include <random>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>
#ifdef _WIN32
#define NOMINMAX
#include <windows.h>
#else
#include <time.h>
#include <pthread.h>
#include <sched.h>
#endif
#ifdef LAB_CANDIDATE
extern "C" void luminorBatchEncode(bcg729EncoderChannelContextStruct**,const int16_t**,uint8_t**,uint8_t*,int,int);
#endif
using Clock=std::chrono::steady_clock; using namespace std::chrono;
using PCM=std::array<int16_t,80>; using G711=std::array<uint8_t,80>; using G729=std::array<uint8_t,10>;
static uint8_t alaw(int16_t v){int p=v,mask=p>=0?0xD5:0x55;if(p<0)p=-p-1; p>>=3;int seg=0;for(int x=p>>5;x;x>>=1)seg++;if(seg>7)return 0x7f^mask;int q=seg<2?(p>>1)&15:(p>>seg)&15;return ((seg<<4)|q)^mask;}
static int16_t unalaw(uint8_t v){v^=0x55;int t=(v&15)<<4;int seg=(v&0x70)>>4;if(seg==0)t+=8;else if(seg==1)t+=0x108;else {t+=0x108;t<<=seg-1;}return (v&0x80)?t:-t;}
static uint8_t ulaw(int16_t v){int p=v,mask=p>=0?0xff:0x7f;if(p<0)p=-p;p=std::min(p,32635)+132;int seg=0;for(int x=p>>8;x;x>>=1)seg++;return ((seg<<4)|((p>>(seg+3))&15))^mask;}
static int16_t unulaw(uint8_t v){v=~v;int t=((v&15)<<3)+132;t<<=(v&0x70)>>4;return (v&0x80)?132-t:t-132;}
using Enc=std::unique_ptr<bcg729EncoderChannelContextStruct,decltype(&closeBcg729EncoderChannel)>;
using Dec=std::unique_ptr<bcg729DecoderChannelContextStruct,decltype(&closeBcg729DecoderChannel)>;
static Enc make_enc(){return Enc(initBcg729EncoderChannel(0),closeBcg729EncoderChannel);} static Dec make_dec(){return Dec(initBcg729DecoderChannel(),closeBcg729DecoderChannel);}
static double cpu_seconds(){
#ifdef _WIN32
 FILETIME a,b,k,u; if(!GetThreadTimes(GetCurrentThread(),&a,&b,&k,&u))return 0;ULARGE_INTEGER x,y;x.LowPart=k.dwLowDateTime;x.HighPart=k.dwHighDateTime;y.LowPart=u.dwLowDateTime;y.HighPart=u.dwHighDateTime;return (x.QuadPart+y.QuadPart)*1e-7;
#else
 timespec t{};clock_gettime(CLOCK_THREAD_CPUTIME_ID,&t);return t.tv_sec+t.tv_nsec*1e-9;
#endif
}
static void wait_until(Clock::time_point due){
#ifdef _WIN32
 struct Timer { HANDLE h; Timer():h(CreateWaitableTimerExW(nullptr,nullptr,0x00000002, TIMER_ALL_ACCESS)){} ~Timer(){if(h)CloseHandle(h);} }; static thread_local Timer timer;
 auto left=duration_cast<nanoseconds>(due-Clock::now()).count();if(left<=0)return;if(timer.h){LARGE_INTEGER t;t.QuadPart=-std::max<int64_t>(1,left/100);if(SetWaitableTimer(timer.h,&t,0,nullptr,nullptr,FALSE)){WaitForSingleObject(timer.h,INFINITE);return;}}
#endif
 std::this_thread::sleep_until(due);
}
static bool pin_thread(unsigned i){
#ifdef _WIN32
 DWORD_PTR process=0,system=0;if(!GetProcessAffinityMask(GetCurrentProcess(),&process,&system))return false;for(unsigned j=0;j<sizeof(DWORD_PTR)*8;j++)if(process&(DWORD_PTR(1)<<j)){if(i==0)return SetThreadAffinityMask(GetCurrentThread(),DWORD_PTR(1)<<j)!=0;--i;}return false;
#else
 cpu_set_t allowed,one;CPU_ZERO(&allowed);if(pthread_getaffinity_np(pthread_self(),sizeof allowed,&allowed))return false;for(int j=0;j<CPU_SETSIZE;j++)if(CPU_ISSET(j,&allowed)){if(i==0){CPU_ZERO(&one);CPU_SET(j,&one);return pthread_setaffinity_np(pthread_self(),sizeof one,&one)==0;}--i;}return false;
#endif
}
struct Config {int calls=100,workers=1,seconds=10,warmup=2,ptime=20,batch=8,seed=174; std::string backend="baseline",mode="realtime",law="pcma",traffic="staggered",audio="synthetic",wav="",direction="both"; bool affinity=false;};
static PCM synthetic(int stream,int f,int seed){PCM p{};std::mt19937 gen((uint32_t)seed*16777619u+(uint32_t)stream*7919u+f);for(int i=0;i<80;i++){double t=(f*80+i)/8000.0;double envelope=0.15+0.75*std::pow(std::sin(t*2.1+stream),2);double hz=110+stream*13+24*std::sin(t*2.3);double v=0;for(int h=1;h<=5;h++)v+=std::sin(6.283185307179586*hz*h*t+stream*.3*h)/h;p[i]=(int16_t)std::clamp(v*envelope*8500+((int)(gen()%801)-400),-32768.0,32767.0);}return p;}
static uint32_t le(const unsigned char*p,int n){uint32_t v=0;for(int i=0;i<n;i++)v|=(uint32_t)p[i]<<(8*i);return v;}
static std::vector<int16_t> read_wav(const std::string&path){std::ifstream f(path,std::ios::binary);if(!f)throw std::runtime_error("WAV unreadable");unsigned char h[12];if(!f.read((char*)h,12)||memcmp(h,"RIFF",4)||memcmp(h+8,"WAVE",4))throw std::runtime_error("Expected RIFF/WAVE");bool fmt=false;std::vector<int16_t> out;while(f.read((char*)h,8)){uint32_t len=le(h+4,4);if(len>100000000)throw std::runtime_error("WAV too large");if(!memcmp(h,"fmt ",4)){if(len<16)throw std::runtime_error("Invalid WAV fmt");std::vector<unsigned char>b(len);if(!f.read((char*)b.data(),len))throw std::runtime_error("Truncated WAV");if(le(b.data(),2)!=1||le(b.data()+2,2)!=1||le(b.data()+4,4)!=8000||le(b.data()+14,2)!=16)throw std::runtime_error("WAV must be PCM16 mono 8000 Hz");fmt=true;}else if(!memcmp(h,"data",4)){std::vector<unsigned char>b(len);if(!f.read((char*)b.data(),len))throw std::runtime_error("Truncated WAV");out.resize(len/2);for(size_t i=0;i<out.size();i++)out[i]=(int16_t)le(&b[i*2],2);}else f.seekg(len,std::ios::cur);if(len%2)f.seekg(1,std::ios::cur);}if(!fmt||out.size()<800)throw std::runtime_error("WAV too short or invalid");return out;}
struct Input { G711 a; G729 b; }; using Corpus=std::vector<std::vector<Input>>;
static Corpus corpus(const Config&c){constexpr int streams=12,frames=400;Corpus d(streams);std::vector<int16_t>w;if(c.audio=="wav")w=read_wav(c.wav);for(int s=0;s<streams;s++){auto enc=make_enc();d[s].resize(frames);for(int f=0;f<frames;f++){auto a=synthetic(s,f,c.seed),b=synthetic(s+17,f,c.seed);if(c.audio=="silence")a.fill(0),b.fill(0);if(!w.empty())for(int i=0;i<80;i++){a[i]=w[(s*1433+f*80+i)%w.size()];b[i]=w[(s*2317+1901+f*80+i)%w.size()];}for(int i=0;i<80;i++)d[s][f].a[i]=c.law=="pcma"?alaw(a[i]):ulaw(a[i]);uint8_t n=0;bcg729Encoder(enc.get(),b.data(),d[s][f].b.data(),&n);if(n!=10)throw std::runtime_error("Unexpected G729 frame length");}}return d;}
struct Channel {Enc enc=make_enc();Dec dec=make_dec();int stream,offset;PCM pcm{};G729 out729{};G711 out711{};Channel(int i):stream(i%12),offset((i*37)%400){} };
static unsigned engine_flags(const std::string& name){
 if(name=="avx2-pitch")return LUM_PITCH;
 if(name=="avx2-fixed")return LUM_FIXED;
 if(name=="avx2-adaptive")return LUM_ADAPTIVE;
 if(name=="avx2-combined"||name=="avx2-combined-multi"||name=="avx2-auto")return LUM_PITCH|LUM_FIXED|LUM_ADAPTIVE;
 return 0;
}
static int lpc_mode(const std::string& n){if(n=="avx2-single")return 1;if(n=="avx2-multi")return 8;if(n=="avx2-lpc-fast")return 2;if(n=="avx2-multi-fast"||n=="avx2-combined-multi")return 3;if(n=="avx2-auto")return 4;return 0;}
static bool is_multi(const std::string& n){return lpc_mode(n)==8||lpc_mode(n)==3||lpc_mode(n)==4;}
static bool valid_candidate(const std::string& n){return n=="scalar"||lpc_mode(n)!=0||engine_flags(n)!=0;}
static void encode_group(std::vector<Channel*>& channels,int n,const Config&c){
 LUM_SCOPE(P_ENCODE);
#ifdef LAB_CANDIDATE
 int mode=lpc_mode(c.backend);
 if(mode){bcg729EncoderChannelContextStruct* ctx[16];const int16_t* in[16];uint8_t* out[16];uint8_t len[16]={};{LUM_SCOPE(P_PREP);for(int i=0;i<n;i++){ctx[i]=channels[i]->enc.get();in[i]=channels[i]->pcm.data();out[i]=channels[i]->out729.data();}}luminorBatchEncode(ctx,in,out,len,n,mode);for(int i=0;i<n;i++)if(len[i]!=10)throw std::runtime_error("G729 candidate frame length");return;}
#endif
 for(int i=0;i<n;i++){uint8_t len=0;bcg729Encoder(channels[i]->enc.get(),channels[i]->pcm.data(),channels[i]->out729.data(),&len);if(len!=10)throw std::runtime_error("G729 frame length");}
}
static uint64_t mix(uint64_t h,uint8_t b){return (h^b)*1099511628211ULL;}
static int selftest(const std::string& mode){if(unalaw(0xd5)!=8||unalaw(0x55)!=-8||unulaw(0xff)!=0||alaw(0)!=0xd5||ulaw(0)!=0xff)return 1;
#ifdef LAB_CANDIDATE
 if(!valid_candidate(mode))return 1;if(mode!="scalar"&&!has_avx2())return 77;
#endif
 uint64_t hash=1469598103934665603ULL;
 for(int batch:{1,4,8,13,16}){std::vector<Channel> ref,trial;for(int j=0;j<batch;j++){ref.emplace_back(j);trial.emplace_back(j);}Config c;c.backend=mode;std::vector<Channel*> group;group.reserve(16);
 for(int f=0;f<140;f++){group.clear();luminor_set_flags(0);for(int j=0;j<batch;j++){auto pcm=synthetic(j,f,174);if(f%19==0)pcm.fill(0);if(f%29==0)for(int i=0;i<80;i++)pcm[i]=i%2?-32768:32767;ref[j].pcm=trial[j].pcm=pcm;uint8_t len=0;bcg729Encoder(ref[j].enc.get(),pcm.data(),ref[j].out729.data(),&len);if(len!=10)return 2;group.push_back(&trial[j]);}
 luminor_set_flags(engine_flags(mode));encode_group(group,batch,c);luminor_set_flags(0);
 for(int j=0;j<batch;j++){if(ref[j].out729!=trial[j].out729){std::cerr<<"Bit mismatch mode="<<mode<<" batch="<<batch<<" frame="<<f<<" channel="<<j<<"\n";return 3;}PCM a,b;bcg729Decoder(ref[j].dec.get(),ref[j].out729.data(),10,0,0,0,a.data());bcg729Decoder(trial[j].dec.get(),trial[j].out729.data(),10,0,0,0,b.data());if(a!=b)return 4;for(auto v:a){hash=mix(hash,(uint8_t)v);hash=mix(hash,(uint8_t)(v>>8));}for(auto v:ref[j].out729)hash=mix(hash,v);}}}
 std::cout<<"PASS codec selftest hash="<<std::hex<<hash<<std::dec<<" mode="<<mode<<"\n";return 0;}
// 0.1 ms up to 100; 1 ms up to 1s; 10 ms up to 60s. Last bin is explicit overflow.
constexpr size_t HIST_BINS=7802;
using Hist=std::array<uint64_t,HIST_BINS>;
static size_t hist_bin(double ms){if(ms<=0)return 0;if(ms<100)return (size_t)(ms*10);if(ms<1000)return 1000+(size_t)(ms-100);if(ms<60000)return 1900+(size_t)((ms-1000)/10);return HIST_BINS-1;}
static double bin_ms(size_t i){if(i<1000)return i*.1;if(i<1900)return 100.0+i-1000;if(i<=7800)return 1000.0+(i-1900)*10;return 60000;}
static double quantile(const Hist&h,uint64_t total,double q){if(!total)return 0;uint64_t n=0;for(size_t i=0;i<h.size();i++){n+=h[i];if(n>=std::ceil(total*q))return bin_ms(i);}return 0;}
static double ms_between(Clock::time_point a,Clock::time_point b){return duration<double,std::milli>(b-a).count();}
struct Stats {uint64_t enc=0,dec=0,packets=0,late=0,missed=0,batches=0,lanes=0,hash=0,wakes=0;double cpu=0,max_ms=0,wall=0;bool pinned=false;Hist hist{},queue_hist{},service_hist{},wake_hist{};std::array<uint64_t,17> batch_hist{};LumProfile profile{};};
struct Live {std::atomic<uint64_t> frames{0},packets{0},late{0};};
static uint64_t due_before(int64_t t,int phase,int ptime){return t>phase?(t-phase+ptime-1)/ptime:0;}
static void worker(int id,const Config&c,const Corpus&d,const Clock::time_point&shared_start,Stats&st,Live&live,std::atomic<int>&ready,std::atomic<bool>&go,std::atomic<bool>&failed){try{
 if(c.affinity)st.pinned=pin_thread(id);
 std::vector<Channel> ch;for(int i=id;i<c.calls;i+=c.workers)ch.emplace_back(i);
 int phases=c.mode=="realtime"&&c.traffic=="staggered"?c.ptime:1;
 std::vector<std::vector<Channel*>> buckets(phases);for(size_t i=0;i<ch.size();i++)buckets[i%phases].push_back(&ch[i]);
 std::vector<Channel*> group;group.reserve(16);int bs=is_multi(c.backend)?c.batch:1;
 bool rt=c.mode=="realtime",forward=c.direction!="decode",reverse=c.direction!="encode";
 auto decode711=c.law=="pcma"?unalaw:unulaw;auto encode711=c.law=="pcma"?alaw:ulaw;
 luminor_set_flags(engine_flags(c.backend));lum_profile_reset();ready++;while(!go.load())std::this_thread::yield();
 const auto start=shared_start,measured=start+seconds(c.warmup),end=measured+seconds(c.seconds),drain=end+milliseconds(c.ptime);
 wait_until(start);bool counting=false;double cpu0=0;Clock::time_point measure_start{};uint64_t tick=0;
 auto begin_measure=[&](){if(!counting){counting=true;cpu0=cpu_seconds();measure_start=Clock::now();}};
 bool finished=false;
 while(!failed.load()&&!finished){
  if(Clock::now()>=(rt?drain:end))break;
  for(int phase=0;phase<phases;phase++){
   auto due=rt?start+milliseconds(tick*c.ptime+phase):Clock::now();auto&bucket=buckets[phase];
   if(rt&&due>=end){finished=true;break;}if(bucket.empty())continue;
   if(rt){bool scheduled_measure=due>=measured;
#ifdef LAB_PROFILE
    lum_profile_enable(scheduled_measure);
#endif
    if(scheduled_measure&&Clock::now()>=measured)begin_measure();
    {LUM_SCOPE(P_WAIT);wait_until(due);}
    if(scheduled_measure){begin_measure();double wake=std::max(0.0,ms_between(due,Clock::now()));st.wake_hist[hist_bin(wake)]++;st.wakes++;}
   }
   for(size_t off=0;off<bucket.size();off+=bs){
    auto group_start=Clock::now();if(group_start>=(rt?drain:end)){finished=true;break;}
    bool record=rt?due>=measured:group_start>=measured;if(record)begin_measure();
#ifdef LAB_PROFILE
    lum_profile_enable(record);
#endif
    if(!rt)due=group_start;int n=(int)std::min<size_t>(bs,bucket.size()-off);
    {LUM_SCOPE(P_SCHED);group.clear();for(int i=0;i<n;i++)group.push_back(bucket[off+i]);}
    for(int f=0;f<c.ptime/10;f++){
     for(auto*x:group){const auto&a=d[x->stream][x->offset];if(forward){LUM_SCOPE(P_G711_IN);for(int k=0;k<80;k++)x->pcm[k]=decode711(a.a[k]);}
      if(reverse){PCM pcm;{LUM_SCOPE(P_DECODE);bcg729Decoder(x->dec.get(),a.b.data(),10,0,0,0,pcm.data());}{LUM_SCOPE(P_G711_OUT);for(int k=0;k<80;k++)x->out711[k]=encode711(pcm[k]);}}}
     if(forward)encode_group(group,n,c);
     for(auto*x:group){x->offset=(x->offset+1)%400;if(record){if(forward)st.hash=mix(st.hash,x->out729[0]);if(reverse)st.hash=mix(st.hash,x->out711[0]);}}
     if(record){if(forward){st.enc+=n;st.batches++;st.lanes+=n;st.batch_hist[n]++;}if(reverse)st.dec+=n;}
    }
    if(record){auto done=Clock::now();int count=n*(forward+reverse);double ms=ms_between(due,done);st.max_ms=std::max(st.max_ms,ms);st.hist[hist_bin(ms)]+=count;st.queue_hist[hist_bin(std::max(0.0,ms_between(due,group_start)))]+=count;st.service_hist[hist_bin(ms_between(group_start,done))]+=count;st.packets+=count;if(rt&&ms>c.ptime)st.late+=count;}
   }
   // publish aggregated counters once per phase, not per batch/frame
   live.frames.store(st.enc+st.dec,std::memory_order_relaxed);live.packets.store(st.packets,std::memory_order_relaxed);live.late.store(st.late,std::memory_order_relaxed);
   if(finished)break;
  }tick++;
 }
#ifdef LAB_PROFILE
 lum_profile_enable(0);lum_profile_get(&st.profile);
#endif
 if(counting){st.cpu=cpu_seconds()-cpu0;st.wall=duration<double>(Clock::now()-measure_start).count();}
 if(rt){uint64_t expected=0;for(int ph=0;ph<phases;ph++)expected+=buckets[ph].size()*(due_before((c.warmup+c.seconds)*1000,ph,c.ptime)-due_before(c.warmup*1000,ph,c.ptime))*(forward+reverse);st.missed=expected>st.packets?expected-st.packets:0;}
 }catch(const std::exception&e){std::cerr<<e.what()<<"\n";failed=true;ready++;}}
static Config parse(int argc,char**argv){Config c;for(int i=1;i<argc;i+=2){if(i+1>=argc)throw std::runtime_error("Missing argument");std::string k=argv[i],v=argv[i+1];if(k=="--calls")c.calls=stoi(v);else if(k=="--workers")c.workers=stoi(v);else if(k=="--seconds")c.seconds=stoi(v);else if(k=="--warmup")c.warmup=stoi(v);else if(k=="--ptime")c.ptime=stoi(v);else if(k=="--batch")c.batch=stoi(v);else if(k=="--seed")c.seed=stoi(v);else if(k=="--backend")c.backend=v;else if(k=="--mode")c.mode=v;else if(k=="--law")c.law=v;else if(k=="--traffic")c.traffic=v;else if(k=="--audio")c.audio=v;else if(k=="--wav")c.wav=v;else if(k=="--direction")c.direction=v;else if(k=="--affinity")c.affinity=v=="1";else throw std::runtime_error("Unknown argument: "+k);}if(c.calls<1||c.calls>20000||c.workers<1||c.workers>64||c.workers>c.calls||c.seconds<1||c.seconds>3600||c.warmup<0||c.warmup>120||(c.ptime!=10&&c.ptime!=20&&c.ptime!=30&&c.ptime!=40)||c.batch<1||c.batch>16||(c.mode!="realtime"&&c.mode!="throughput")||(c.law!="pcma"&&c.law!="pcmu")||(c.traffic!="staggered"&&c.traffic!="aligned")||(c.audio!="synthetic"&&c.audio!="silence"&&c.audio!="wav")||(c.direction!="both"&&c.direction!="encode"&&c.direction!="decode"))throw std::runtime_error("Invalid configuration");return c;}
int main(int argc,char**argv){try{if(argc==2&&std::string(argv[1])=="--selftest")return selftest(
#ifdef LAB_CANDIDATE
 "avx2-multi"
#else
 "baseline"
#endif
 );if(argc==3&&std::string(argv[1])=="--selftest-mode")return selftest(argv[2]);if(argc==2&&std::string(argv[1])=="--info"){std::cout<<"{\"avx2\":"<<(has_avx2()?"true":"false")<<",\"logical_cpus\":"<<std::thread::hardware_concurrency()<<"}\n";return 0;}auto c=parse(argc,argv);
#ifdef LAB_CANDIDATE
 if(!valid_candidate(c.backend))throw std::runtime_error("Invalid candidate backend");if(c.backend!="scalar"&&!has_avx2())throw std::runtime_error("AVX2 unavailable");
#else
 if(c.backend!="baseline")throw std::runtime_error("Baseline executable only");
#endif
 std::cout<<"{\"type\":\"phase\",\"message\":\"Preparando corpus G.711/G.729 fora da medicao\"}"<<std::endl;auto d=corpus(c);std::vector<Stats> stats(c.workers);std::vector<Live> lives(c.workers);std::vector<std::thread> threads;std::atomic<int> ready{0};std::atomic<bool>go{false},failed{false};auto start=Clock::now();for(int i=0;i<c.workers;i++)threads.emplace_back(worker,i,std::cref(c),std::cref(d),std::cref(start),std::ref(stats[i]),std::ref(lives[i]),std::ref(ready),std::ref(go),std::ref(failed));while(ready<c.workers&&!failed)std::this_thread::sleep_for(milliseconds(2));start=Clock::now()+milliseconds(50);go=true;uint64_t prev=0;auto last=start;while(!failed&&Clock::now()<start+seconds(c.warmup+c.seconds)){std::this_thread::sleep_for(milliseconds(500));uint64_t f=0,p=0,l=0;for(auto&x:lives){f+=x.frames.load();p+=x.packets.load();l+=x.late.load();}auto now=Clock::now();std::cout<<"{\"type\":\"progress\",\"elapsed\":"<<duration<double>(now-start).count()<<",\"frames\":"<<f<<",\"fps\":"<<(f-prev)/duration<double>(now-last).count()<<",\"packets\":"<<p<<",\"late\":"<<l<<"}"<<std::endl;prev=f;last=now;}for(auto&t:threads)t.join();if(failed)throw std::runtime_error("Worker failed");Stats s;for(auto &x:stats){s.enc+=x.enc;s.dec+=x.dec;s.packets+=x.packets;s.late+=x.late;s.missed+=x.missed;s.batches+=x.batches;s.lanes+=x.lanes;s.cpu+=x.cpu;s.hash^=x.hash;s.max_ms=std::max(s.max_ms,x.max_ms);s.wakes+=x.wakes;s.wall=std::max(s.wall,x.wall);for(size_t i=0;i<s.hist.size();i++){s.hist[i]+=x.hist[i];s.queue_hist[i]+=x.queue_hist[i];s.service_hist[i]+=x.service_hist[i];s.wake_hist[i]+=x.wake_hist[i];}for(int i=0;i<17;i++)s.batch_hist[i]+=x.batch_hist[i];for(int i=0;i<P_COUNT;i++){s.profile.ns[i]+=x.profile.ns[i];s.profile.calls[i]+=x.profile.calls[i];}}double f=s.enc+s.dec,den=c.seconds;double equiv=f/(c.direction=="both"?200:100)/den;std::cout<<"{\"type\":\"result\",\"encodes\":"<<s.enc<<",\"decodes\":"<<s.dec<<",\"packets\":"<<s.packets<<",\"late\":"<<s.late<<",\"missing\":"<<s.missed<<",\"cpu_seconds\":"<<s.cpu<<",\"cpu_percent_workers\":"<<100*s.cpu/(c.workers*den)<<",\"fps\":"<<f/den<<",\"equivalent_calls\":"<<equiv<<",\"cpu_us_per_frame\":"<<(f?1e6*s.cpu/f:0)<<",\"p50_ms\":"<<quantile(s.hist,s.packets,.5)<<",\"p95_ms\":"<<quantile(s.hist,s.packets,.95)<<",\"p99_ms\":"<<quantile(s.hist,s.packets,.99)<<",\"queue_p99_ms\":"<<quantile(s.queue_hist,s.packets,.99)<<",\"service_p99_ms\":"<<quantile(s.service_hist,s.packets,.99)<<",\"wake_p99_ms\":"<<quantile(s.wake_hist,s.wakes,.99)<<",\"latency_overflow\":"<<s.hist.back()<<",\"measurement_wall_seconds\":"<<s.wall<<",\"max_ms\":"<<s.max_ms<<",\"batch_mean\":"<<(s.batches?double(s.lanes)/s.batches:0)<<",\"checksum\":\""<<std::hex<<s.hash<<std::dec<<"\",\"workers\":[";for(int i=0;i<c.workers;i++){if(i)std::cout<<",";auto &x=stats[i];std::cout<<"{\"id\":"<<i<<",\"cpu_percent\":"<<100*x.cpu/den<<",\"frames\":"<<x.enc+x.dec<<",\"pinned\":"<<(x.pinned?"true":"false")<<"}";}std::cout<<"],\"batch_hist\":[";for(int i=0;i<17;i++){if(i)std::cout<<",";std::cout<<s.batch_hist[i];}std::cout<<"],\"profile\":[";
#ifdef LAB_PROFILE
 bool first=true;for(int i=0;i<P_COUNT;i++)if(s.profile.calls[i]){if(!first)std::cout<<",";first=false;std::cout<<"{\"name\":\""<<lum_profile_names[i]<<"\",\"ns\":"<<s.profile.ns[i]<<",\"calls\":"<<s.profile.calls[i]<<"}";}
#endif
 std::cout<<"]}"<<std::endl;return 0;}catch(const std::exception&e){std::cerr<<e.what()<<"\n";return 1;}}
