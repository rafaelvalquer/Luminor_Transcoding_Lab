#pragma once
#ifdef _MSC_VER
#include <intrin.h>
inline bool has_avx2(){int a[4];__cpuid(a,0);if(a[0]<7)return false;__cpuid(a,1);if((a[2] & ((1<<27)|(1<<28)))!=((1<<27)|(1<<28)))return false;if((_xgetbv(0)&6)!=6)return false;__cpuidex(a,7,0);return (a[1]&(1<<5))!=0;}
#else
inline bool has_avx2(){__builtin_cpu_init();return __builtin_cpu_supports("avx2");}
#endif
