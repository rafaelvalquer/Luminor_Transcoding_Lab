#ifndef LUMINOR_POSTFILTER_RESIDUAL_AVX2_H
#define LUMINOR_POSTFILTER_RESIDUAL_AVX2_H

#include <immintrin.h>
#include <stdint.h>

#include "fixed_wrap.h"

__attribute__((target("avx2")))
static inline __m128i lum_residual_narrow(__m256i values)
{
    return _mm_packs_epi32(_mm256_castsi256_si128(values), _mm256_extracti128_si256(values, 1));
}

/* Eight time positions share the same LPC coefficients. Each pair of adjacent
 * taps is summed modulo 2^32 in its own lane. Speech must include ten preceding
 * samples. Both outputs are contiguous buffers of 40 samples. */
__attribute__((target("avx2")))
static inline void lum_postfilter_residual_avx2(const int16_t *speech, const int16_t lpc[10],
                                               int16_t residual[40], int16_t scaled[40])
{
    __m256i pairs[5];
    for (int tap = 0; tap < 5; ++tap) {
        const uint32_t codes = (uint16_t)lpc[2 * tap] | ((uint32_t)(uint16_t)lpc[2 * tap + 1] << 16);
        pairs[tap] = _mm256_set1_epi32(lum_signed32(codes));
    }
    const __m256i rounding = _mm256_set1_epi32(2048);
    const __m256i quarter_rounding = _mm256_set1_epi32(2);
    for (int sample = 0; sample < 40; sample += 8) {
        const __m128i input = _mm_loadu_si128((const __m128i *)(speech + sample));
        __m256i acc = _mm256_add_epi32(_mm256_slli_epi32(_mm256_cvtepi16_epi32(input), 12), rounding);
        for (int tap = 0; tap < 5; ++tap) {
            const int16_t *history = speech + sample - 2 * tap - 1;
            const __m128i first = _mm_loadu_si128((const __m128i *)history);
            const __m128i second = _mm_loadu_si128((const __m128i *)(history - 1));
            const __m256i samples = _mm256_inserti128_si256(
                _mm256_castsi128_si256(_mm_unpacklo_epi16(first, second)), _mm_unpackhi_epi16(first, second), 1);
            acc = _mm256_add_epi32(acc, _mm256_madd_epi16(samples, pairs[tap]));
        }
        const __m128i output = lum_residual_narrow(_mm256_srai_epi32(acc, 12));
        _mm_storeu_si128((__m128i *)(residual + sample), output);
        const __m256i quarter = _mm256_srai_epi32(_mm256_add_epi32(_mm256_cvtepi16_epi32(output), quarter_rounding), 2);
        _mm_storeu_si128((__m128i *)(scaled + sample), lum_residual_narrow(quarter));
    }
}

#endif
