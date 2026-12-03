#include "luminor_simd.h"
#include "luminor_runtime.h"
#include <immintrin.h>
#include <string.h>
/* Use 32-bit products, then widen BEFORE addition. Handles -32768 * -32768. */
void luminor_corr_single(const int16_t *x,int64_t *r) {
 for(int lag=0;lag<13;lag++) {
  __m256i lo=_mm256_setzero_si256(),hi=lo; int j=lag; int64_t sums[8];
  for(;j+8<=240;j+=8){
   __m256i a=_mm256_cvtepi16_epi32(_mm_loadu_si128((const __m128i*)(x+j)));
   __m256i b=_mm256_cvtepi16_epi32(_mm_loadu_si128((const __m128i*)(x+j-lag)));
   __m256i p=_mm256_mullo_epi32(a,b);
   lo=_mm256_add_epi64(lo,_mm256_cvtepi32_epi64(_mm256_castsi256_si128(p)));
   hi=_mm256_add_epi64(hi,_mm256_cvtepi32_epi64(_mm256_extracti128_si256(p,1)));
  }
  _mm256_storeu_si256((__m256i*)sums,lo); _mm256_storeu_si256((__m256i*)(sums+4),hi);
  int64_t t=0; for(int k=0;k<8;k++)t+=sums[k]; for(;j<240;j++)t+=(int64_t)x[j]*x[j-lag]; r[lag]=t;
 }
}
void luminor_corr_multi(const int16_t x[16][240],int count,int64_t r[16][13]) {
 /* One AVX2 register contains 8 independent int32 channels. MC16 = two groups. */
 for(int base=0;base<count;base+=8){
  int32_t soa[240][8]={{0}}; int n=count-base<8?count-base:8;
  {LUM_SCOPE(P_TRANSPOSE);for(int c=0;c<n;c++)for(int j=0;j<240;j++)soa[j][c]=x[base+c][j];}
  for(int lag=0;lag<13;lag++){
   __m256i lo=_mm256_setzero_si256(),hi=lo; int64_t sums[8];
   for(int j=lag;j<240;j++){
    __m256i p=_mm256_mullo_epi32(_mm256_loadu_si256((const __m256i*)soa[j]),_mm256_loadu_si256((const __m256i*)soa[j-lag]));
    lo=_mm256_add_epi64(lo,_mm256_cvtepi32_epi64(_mm256_castsi256_si128(p)));
    hi=_mm256_add_epi64(hi,_mm256_cvtepi32_epi64(_mm256_extracti128_si256(p,1)));
   }
   _mm256_storeu_si256((__m256i*)sums,lo);_mm256_storeu_si256((__m256i*)(sums+4),hi);
   for(int c=0;c<n;c++)r[base+c][lag]=sums[c];
  }
 }
}

/* Exact modulo-2^32 sum of 16-bit products, matching upstream ADD32/MAC16_16.
 * VPMADDWD wraps the exceptional pair (-32768,-32768) as required here.
 * LPC uses int64 sums and deliberately does NOT use this routine. */
static int32_t signed_bits(uint32_t u){int32_t v;memcpy(&v,&u,4);return v;}
static uint32_t reduce32(__m256i v){uint32_t z[8];_mm256_storeu_si256((__m256i*)z,v);uint32_t s=0;for(int i=0;i<8;i++)s+=z[i];return s;}
int32_t luminor_dot32(const int16_t *a,const int16_t *b,int n){
 __m256i acc=_mm256_setzero_si256();int i=0;
 for(;i+16<=n;i+=16)acc=_mm256_add_epi32(acc,_mm256_madd_epi16(_mm256_loadu_si256((const __m256i*)(a+i)),_mm256_loadu_si256((const __m256i*)(b+i))));
 uint32_t s=reduce32(acc);for(;i<n;i++)s+=(uint32_t)((int32_t)a[i]*b[i]);return signed_bits(s);
}
int32_t luminor_pitch_dot(const int16_t *a,const int16_t *b){
 __m256i acc=_mm256_setzero_si256(),mask=_mm256_set1_epi32(0xffff);
 for(int i=0;i<80;i+=16){__m256i x=_mm256_and_si256(_mm256_loadu_si256((const __m256i*)(a+i)),mask);acc=_mm256_add_epi32(acc,_mm256_madd_epi16(x,_mm256_loadu_si256((const __m256i*)(b+i))));}return signed_bits(reduce32(acc));
}
/* MULT16_32_Q12 = a*(b>>12) + ((a*(b&4095))>>12), using signed arithmetic
 * shift, 32-bit product and modulo-32 addition, not a rounded 64-bit dot. */
int32_t luminor_q12_dot(const int16_t *a,const int32_t *b,int n){
 __m256i acc=_mm256_setzero_si256(),mask=_mm256_set1_epi32(4095);int i=0;
 for(;i+8<=n;i+=8){__m256i x=_mm256_cvtepi16_epi32(_mm_loadu_si128((const __m128i*)(a+i))),y=_mm256_loadu_si256((const __m256i*)(b+i));__m256i hi=_mm256_mullo_epi32(x,_mm256_srai_epi32(y,12)),lo=_mm256_srai_epi32(_mm256_mullo_epi32(x,_mm256_and_si256(y,mask)),12);acc=_mm256_add_epi32(acc,_mm256_add_epi32(hi,lo));}
 uint32_t s=reduce32(acc);for(;i<n;i++){int32_t lo=(int32_t)a[i]*(b[i]&4095);s+=(uint32_t)a[i]*(uint32_t)(b[i]>>12)+(uint32_t)(lo>>12);}return signed_bits(s);
}
/* Fast LPC: multiply adjacent pairs, widen to 64-bit with the exceptional
 * positive 2^31 correction, accumulate only the requested lags. */
static void accumulate_pairs(__m256i p,__m256i *lo,__m256i *hi){
 __m128i a=_mm256_castsi256_si128(p),b=_mm256_extracti128_si256(p,1);
 __m256i x=_mm256_cvtepi32_epi64(a),y=_mm256_cvtepi32_epi64(b),mask=_mm256_set1_epi64x(4294967296LL),bad=_mm256_set1_epi64x(-2147483648LL);
 x=_mm256_add_epi64(x,_mm256_and_si256(_mm256_cmpeq_epi64(x,bad),mask));y=_mm256_add_epi64(y,_mm256_and_si256(_mm256_cmpeq_epi64(y,bad),mask));
 *lo=_mm256_add_epi64(*lo,x);*hi=_mm256_add_epi64(*hi,y);
}
void luminor_corr_single_fast(const int16_t *x,int64_t *r,int lags){
 for(int lag=0;lag<lags;lag++){__m256i lo=_mm256_setzero_si256(),hi=lo;int j=lag;int64_t a[8];
  for(;j+16<=240;j+=16)accumulate_pairs(_mm256_madd_epi16(_mm256_loadu_si256((const __m256i*)(x+j)),_mm256_loadu_si256((const __m256i*)(x+j-lag))),&lo,&hi);
  _mm256_storeu_si256((__m256i*)a,lo);_mm256_storeu_si256((__m256i*)(a+4),hi);int64_t s=0;for(int k=0;k<8;k++)s+=a[k];for(;j<240;j++)s+=(int64_t)x[j]*x[j-lag];r[lag]=s;
 }
}
static __m256i pair_rows(__m128i a,__m128i b){return _mm256_inserti128_si256(_mm256_castsi128_si256(_mm_unpacklo_epi16(a,b)),_mm_unpackhi_epi16(a,b),1);}
void luminor_corr_multi_fast(const int16_t x[16][240],int count,int64_t r[16][13],int lags){
 for(int base=0;base<count;base+=8){int n=count-base<8?count-base:8;
  if(n<4){for(int c=0;c<n;c++)luminor_corr_single_fast(x[base+c],r[base+c],lags);continue;}
  int16_t soa[240][8];{LUM_SCOPE(P_TRANSPOSE);for(int j=0;j<240;j++){for(int c=0;c<n;c++)soa[j][c]=x[base+c][j];for(int c=n;c<8;c++)soa[j][c]=0;}}
  for(int lag=0;lag<lags;lag++){__m256i lo=_mm256_setzero_si256(),hi=lo;int j=lag;int64_t a[8];
   for(;j+1<240;j+=2){__m256i u=pair_rows(_mm_loadu_si128((const __m128i*)soa[j]),_mm_loadu_si128((const __m128i*)soa[j+1])),v=pair_rows(_mm_loadu_si128((const __m128i*)soa[j-lag]),_mm_loadu_si128((const __m128i*)soa[j+1-lag]));accumulate_pairs(_mm256_madd_epi16(u,v),&lo,&hi);}
   _mm256_storeu_si256((__m256i*)a,lo);_mm256_storeu_si256((__m256i*)(a+4),hi);for(int c=0;c<n;c++)r[base+c][lag]=a[c]+(j<240?(int64_t)soa[j][c]*soa[j-lag][c]:0);
  }
 }
}

void luminor_corr_soa(const int16_t history[3][80][16], int newest, int count,
                      const int16_t weights[240], int64_t output[16][13], int lags)
{
    for (int base = 0; base < count; base += 8) {
        int16_t weighted[240][8];
        int64_t raw[13][8];
        const int active = count - base < 8 ? count - base : 8;
        {
            LUM_SCOPE(P_SOA_WINDOW);
            for (int frame = 0; frame < 3; ++frame) {
                const int slot = (newest + 1 + frame) % 3;
                for (int sample = 0; sample < 80; ++sample) {
                    const int i = frame * 80 + sample;
                    const __m128i row = _mm_loadu_si128((const __m128i *)&history[slot][sample][base]);
                    const __m128i result = _mm_mulhrs_epi16(row, _mm_set1_epi16(weights[i]));
                    _mm_storeu_si128((__m128i *)weighted[i], result);
                }
            }
        }
        {
            LUM_SCOPE(P_SOA_CORR);
            for (int lag = 0; lag < lags; ++lag) {
                __m256i lo = _mm256_setzero_si256(), hi = lo;
                int i = lag;
                for (; i + 1 < 240; i += 2) {
                    const __m256i current = pair_rows(_mm_loadu_si128((const __m128i *)weighted[i]),
                                                      _mm_loadu_si128((const __m128i *)weighted[i + 1]));
                    const __m256i previous = pair_rows(_mm_loadu_si128((const __m128i *)weighted[i - lag]),
                                                       _mm_loadu_si128((const __m128i *)weighted[i + 1 - lag]));
                    accumulate_pairs(_mm256_madd_epi16(current, previous), &lo, &hi);
                }
                _mm256_storeu_si256((__m256i *)raw[lag], lo);
                _mm256_storeu_si256((__m256i *)(raw[lag] + 4), hi);
                if (i < 240) {
                    for (int lane = 0; lane < active; ++lane) {
                        raw[lag][lane] += (int32_t)weighted[i][lane] * weighted[i - lag][lane];
                    }
                }
            }
        }
        {
            LUM_SCOPE(P_SOA_SCATTER);
            for (int lane = 0; lane < active; ++lane) {
                for (int lag = 0; lag < lags; ++lag) output[base + lane][lag] = raw[lag][lane];
            }
        }
    }
}
