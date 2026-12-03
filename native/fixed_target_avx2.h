#pragma once

#include <immintrin.h>
#include <stdint.h>
#include <string.h>

enum { LUM_FIXED_SIZE = 40, LUM_FIXED_LANES = 8 };

/* Each lane accumulates one output lag, avoiding a horizontal sum per lag. */
__attribute__((target("avx2")))
static inline void lum_fixed_target_avx2(const int16_t target[LUM_FIXED_SIZE],
                                         const int16_t impulse[LUM_FIXED_SIZE],
                                         int32_t output[LUM_FIXED_SIZE]) {
    uint32_t pairs[LUM_FIXED_SIZE + LUM_FIXED_LANES - 2];
    for (int i = 0; i < LUM_FIXED_SIZE - 1; ++i) {
        pairs[i] = (uint16_t)target[i] | ((uint32_t)(uint16_t)target[i + 1] << 16);
    }
    pairs[LUM_FIXED_SIZE - 1] = (uint16_t)target[LUM_FIXED_SIZE - 1];
    for (int i = LUM_FIXED_SIZE; i < LUM_FIXED_SIZE + LUM_FIXED_LANES - 2; ++i) {
        pairs[i] = 0;
    }

    for (int lag = 0; lag < LUM_FIXED_SIZE; lag += LUM_FIXED_LANES) {
        __m256i sum = _mm256_setzero_si256();
        for (int tap = 0; tap < LUM_FIXED_SIZE - lag; tap += 2) {
            int32_t coefficients;
            /* Adjacent int16_t taps form the low and high halves on x86. */
            memcpy(&coefficients, impulse + tap, sizeof(coefficients));
            const __m256i x = _mm256_loadu_si256((const __m256i *)(pairs + lag + tap));
            sum = _mm256_add_epi32(sum, _mm256_madd_epi16(x, _mm256_set1_epi32(coefficients)));
        }
        _mm256_storeu_si256((__m256i *)(output + lag), sum);
    }
}
