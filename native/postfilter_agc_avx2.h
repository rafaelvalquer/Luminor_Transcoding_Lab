/* SPDX-License-Identifier: GPL-3.0-or-later */
#ifndef LUMINOR_POSTFILTER_AGC_AVX2_H
#define LUMINOR_POSTFILTER_AGC_AVX2_H

#include <immintrin.h>
#include <stdint.h>

enum { LUM_AGC_SAMPLES = 40, LUM_AGC_LANES = 8 };

/* One subframe of post-filter gain recurrence. A clear bit in energy_mask
 * denotes zero denominator energy. The upstream numerator/denominator gain
 * calculation is outside this primitive. Inputs and PCM are sample-major. */
__attribute__((target("avx2")))
static inline void lum_postfilter_agc_avx2(const int16_t input[LUM_AGC_SAMPLES][LUM_AGC_LANES],
    const int16_t scaling[LUM_AGC_LANES], uint8_t energy_mask, int16_t previous[LUM_AGC_LANES],
    int16_t output[LUM_AGC_SAMPLES][LUM_AGC_LANES])
{
    const __m128i bits = _mm_setr_epi16(1, 2, 4, 8, 16, 32, 64, 128);
    const __m128i bypass = _mm_cmpeq_epi16(_mm_and_si128(bits, _mm_set1_epi16(energy_mask)),
        _mm_setzero_si128());
    const __m128i factor = _mm_set1_epi16(29491);
    const __m128i delta = _mm_andnot_si128(bypass, _mm_loadu_si128((const __m128i *)scaling));
    __m128i gain = _mm_andnot_si128(bypass, _mm_loadu_si128((const __m128i *)previous));

    for (int i = 0; i < LUM_AGC_SAMPLES; ++i) {
        const __m128i sample = _mm_loadu_si128((const __m128i *)input[i]);
        gain = _mm_add_epi16(delta, _mm_mulhrs_epi16(gain, factor));

        /* Arithmetic Q12 followed by narrowing retains product bits 12..27. */
        const __m128i low = _mm_mullo_epi16(gain, sample);
        const __m128i high = _mm_mulhi_epi16(gain, sample);
        const __m128i scaled = _mm_or_si128(_mm_srli_epi16(low, 12), _mm_slli_epi16(high, 4));
        _mm_storeu_si128((__m128i *)output[i], _mm_blendv_epi8(scaled, sample, bypass));
    }
    _mm_storeu_si128((__m128i *)previous, gain);
}

#endif
