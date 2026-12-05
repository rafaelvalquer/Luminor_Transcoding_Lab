#pragma once
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
/* All flags are thread local; set once per worker, never per RTP packet. */
enum { LUM_PITCH=1, LUM_FIXED=2, LUM_ADAPTIVE=4 };
void luminor_set_flags(unsigned flags);
#ifndef __cplusplus
extern _Thread_local unsigned luminor_flags_value;
static inline unsigned luminor_get_flags(void){return luminor_flags_value;}
#endif
int32_t luminor_dot32(const int16_t *a,const int16_t *b,int n);
int32_t luminor_pitch_dot(const int16_t *a,const int16_t *b);
int32_t luminor_q12_dot(const int16_t *a,const int32_t *b,int n);
enum { P_ENCODE,P_DECODE,P_G711_IN,P_G711_OUT,P_PREP,P_WINDOW,P_LPC_SIMD,P_TRANSPOSE,P_LPC,P_LSP_CONV,P_LSP_QUANT,P_WEIGHTED,P_PITCH,P_PITCH_CORR,P_ADAPTIVE,P_GAIN_ADAPT,P_FIXED,P_PHI,P_GAIN_QUANT,P_SYNTH,P_PREPROCESS,P_POSTFILTER,P_POSTPROCESS,P_SCHED_WAIT,P_SCHED,P_LEVINSON,P_CORRELATE,P_PHI_DIAGONAL,
       P_SOA_WINDOW,P_SOA_CORR,P_SOA_STATE,P_SOA_SCATTER,
       P_PF_RESIDUAL,P_PF_DELAY_SEARCH,P_PF_ENERGY,P_PF_LONG_TERM,P_PF_TILT,P_PF_SHORT_TERM,P_PF_GAIN,P_PF_HISTORY,P_COUNT };
extern const char *const lum_profile_names[P_COUNT];
typedef struct {uint64_t ns[P_COUNT], calls[P_COUNT], inclusive_ns[P_COUNT];} LumProfile;
typedef struct {int id;uint64_t start, child;void *parent;} LumScope;
void lum_profile_reset(void);
void lum_profile_enable(int enabled);
void lum_profile_get(LumProfile *p);
void lum_enter(LumScope *s,int id);
void lum_exit(LumScope *s);
#ifdef __cplusplus
}
struct LumGuard { LumScope s; explicit LumGuard(int id){lum_enter(&s,id);} ~LumGuard(){lum_exit(&s);} LumGuard(const LumGuard&)=delete; };
#ifdef LAB_PROFILE
#define LUM_JOIN_I(a,b) a##b
#define LUM_JOIN(a,b) LUM_JOIN_I(a,b)
#define LUM_SCOPE(ID) LumGuard LUM_JOIN(lum_scope_,__LINE__)(ID)
#else
#define LUM_SCOPE(ID) ((void)0)
#endif
#else
#ifdef LAB_PROFILE
#define LUM_SCOPE(ID) LumScope lum_scope __attribute__((cleanup(lum_exit))); lum_enter(&lum_scope,ID)
#else
#define LUM_SCOPE(ID) ((void)0)
#endif
#endif
