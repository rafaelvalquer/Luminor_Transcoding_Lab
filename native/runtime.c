#include "luminor_runtime.h"
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#else
#include <time.h>
#endif
_Thread_local unsigned luminor_flags_value;
static _Thread_local int active;
static _Thread_local LumProfile accum;
static _Thread_local LumScope *top;
#ifdef _WIN32
static _Thread_local uint64_t freq;
#endif
const char *const lum_profile_names[P_COUNT]={"Encoder G.729 (restante)","Decoder G.729 (restante)","G.711 decode","G.711 encode","Preparacao batch (restante)","Janela LPC / preparacao","Kernel LPC SIMD (restante)","Transposicao AoS para SoA","LPC / autocorrelacao restante","LP para LSP","LSP quantizacao","Weighted speech","Open-loop pitch (restante)","Pitch correlations","Adaptive codebook","Adaptive gain","Fixed codebook (restante)","Fixed codebook Phi","Gain quantization","Synthesis filter","Preprocessing","Postfilter","Postprocessing","Espera timer","Agendamento / fila","Levinson-Durbin","Correlate vectors","Fixed codebook Phi diagonal","SoA: janela","SoA: autocorrelacao","SoA: atualizacao de estado","SoA: distribuicao LPC",
 "Postfilter residual","Postfilter delay search","Postfilter energy","Postfilter long-term","Postfilter tilt",
 "Postfilter short-term","Postfilter gain control","Postfilter history"};
void luminor_set_flags(unsigned f){luminor_flags_value=f;}
static uint64_t now_ns(void){
#ifdef _WIN32
 LARGE_INTEGER t;if(!freq){LARGE_INTEGER f;QueryPerformanceFrequency(&f);freq=(uint64_t)f.QuadPart;}QueryPerformanceCounter(&t);uint64_t v=(uint64_t)t.QuadPart;return v/freq*1000000000ULL+(v%freq)*1000000000ULL/freq;
#else
 struct timespec t;clock_gettime(CLOCK_MONOTONIC,&t);return (uint64_t)t.tv_sec*1000000000ULL+t.tv_nsec;
#endif
}
void lum_profile_reset(void){memset(&accum,0,sizeof accum);top=0;active=0;}
void lum_profile_enable(int x){active=x;}
void lum_profile_get(LumProfile *p){*p=accum;}
void lum_enter(LumScope *s,int id){s->id=-1;s->parent=0;s->child=0;s->start=0;if(!active)return;s->id=id;s->parent=top;top=s;s->start=now_ns();}
void lum_exit(LumScope *s){if(s->id<0)return;uint64_t t=now_ns()-s->start;accum.ns[s->id]+=t>s->child?t-s->child:0;accum.inclusive_ns[s->id]+=t;accum.calls[s->id]++;top=(LumScope*)s->parent;if(top)top->child+=t;}
