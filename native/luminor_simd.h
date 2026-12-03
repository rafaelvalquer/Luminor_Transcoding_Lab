#pragma once
#include <stdint.h>
#ifdef __cplusplus
extern "C" {
#endif
void luminor_corr_single(const int16_t *x,int64_t *r);
void luminor_corr_multi(const int16_t x[16][240],int count,int64_t r[16][13]);
#ifdef __cplusplus
}
#endif
#ifdef __cplusplus
extern "C" {
#endif
void luminor_corr_single_fast(const int16_t *x,int64_t *r,int lags);
void luminor_corr_multi_fast(const int16_t x[16][240],int count,int64_t r[16][13],int lags);
void luminor_corr_soa(const int16_t history[3][80][16], int newest, int count,
                      const int16_t weights[240], int64_t output[16][13], int lags);
#ifdef __cplusplus
}
#endif
