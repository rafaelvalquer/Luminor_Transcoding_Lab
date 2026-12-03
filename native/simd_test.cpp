#include "luminor_simd.h"
#include "luminor_runtime.h"
#include "cpu.hpp"
#include <random>
#include <iostream>
#include <chrono>
#include <cstring>
int main(){if(!has_avx2()){std::cout<<"SKIP: AVX2 unsupported\n";return 77;}std::mt19937 gen(174);int16_t x[16][240];int64_t ref[16][13],r[16][13];for(int t=0;t<150;t++){for(auto &ch:x)for(auto &v:ch)v=t==0?-32768:t==1?32767:t==2?0:(int16_t)gen();for(int c=0;c<16;c++)for(int k=0;k<13;k++){ref[c][k]=0;for(int j=k;j<240;j++)ref[c][k]+=(int64_t)x[c][j]*x[c][j-k];}for(int c=0;c<16;c++){luminor_corr_single(x[c],r[c]);if(memcmp(r[c],ref[c],sizeof r[c]))return 1;luminor_corr_single_fast(x[c],r[c],13);if(memcmp(r[c],ref[c],sizeof r[c]))return 3;}for(int n=1;n<=16;n++){luminor_corr_multi(x,n,r);if(memcmp(ref,r,n*sizeof r[0]))return 2;luminor_corr_multi_fast(x,n,r,13);if(memcmp(ref,r,n*sizeof r[0]))return 4;}}for(int t=0;t<1000;t++){int16_t a[80],b[80];int32_t q[80];for(int i=0;i<80;i++){a[i]=t==0?-32768:(int16_t)gen();b[i]=t==0?-32768:(int16_t)gen();q[i]=(int32_t)gen();}for(int n=1;n<=80;n++){uint32_t d=0,e=0;for(int i=0;i<n;i++){d+=(uint32_t)((int32_t)a[i]*b[i]);e+=(uint32_t)a[i]*(uint32_t)(q[i]>>12)+(uint32_t)(((int32_t)a[i]*(q[i]&4095))>>12);}if((uint32_t)luminor_dot32(a,b,n)!=d||(uint32_t)luminor_q12_dot(a,q,n)!=e)return 5;}uint32_t d=0;for(int i=0;i<80;i+=2)d+=(uint32_t)((int32_t)a[i]*b[i]);if((uint32_t)luminor_pitch_dot(a,b)!=d)return 6;}std::cout<<"PASS: scalar vs AVX2 single / MC1..16, 150 LPC sequences + 1000 dot/pitch/Q12 sequences including extremes\n";}
