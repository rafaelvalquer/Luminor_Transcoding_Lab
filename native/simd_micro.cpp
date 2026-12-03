#include "luminor_simd.h"
#include "cpu.hpp"
#include <chrono>
#include <iostream>
#include <random>
#include <cstdint>
#include <array>
#include <vector>
#include <algorithm>
static volatile int64_t sink;
static void scalar(const int16_t*x,int64_t*r){for(int l=0;l<13;l++){int64_t a=0;for(int j=l;j<240;j++)a+=(int64_t)x[j]*x[j-l];r[l]=a;}}
int main(){if(!has_avx2()){std::cerr<<"AVX2 unsupported\n";return 77;}std::mt19937 g(174);int16_t x[16][240];int64_t r[16][13];for(auto&ch:x)for(auto&v:ch)v=(int16_t)g();std::cout<<"[";bool first=true;for(int mode=0;mode<9;mode++){int n=mode<2||mode==5?1:mode==2||mode==6?4:mode==3||mode==7?8:16;std::vector<double> vals;for(int rep=0;rep<5;rep++){int loops=4000;auto t=std::chrono::steady_clock::now();for(int i=0;i<loops;i++){x[0][0]=(int16_t)i;if(mode==0)scalar(x[0],r[0]);else if(mode==1)luminor_corr_single(x[0],r[0]);else if(mode<5)luminor_corr_multi(x,n,r);else if(mode==5)luminor_corr_single_fast(x[0],r[0],13);else luminor_corr_multi_fast(x,n,r,13);sink=r[0][i%13];}vals.push_back(std::chrono::duration<double,std::nano>(std::chrono::steady_clock::now()-t).count()/(loops*n));}std::sort(vals.begin(),vals.end());if(!first)std::cout<<",";first=false;std::cout<<"{\"mode\":\""<<(mode==0?"scalar":mode==1?"single":mode==2?"mc4":mode==3?"mc8":mode==4?"mc16":mode==5?"single-fast":mode==6?"mc4-fast":mode==7?"mc8-fast":"mc16-fast")<<"\",\"ns_per_channel\":"<<vals[2]<<",\"channels\":"<<n<<"}";}std::cout<<"]\n";}
