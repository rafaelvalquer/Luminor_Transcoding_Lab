/* SPDX-License-Identifier: GPL-3.0-or-later */
#ifndef LUMINOR_ADAPTIVE_INTERP_AVX2_H
#define LUMINOR_ADAPTIVE_INTERP_AVX2_H

#include <stdint.h>

#if (defined(__i386__) || defined(__x86_64__)) && (defined(__GNUC__) || defined(__clang__))
#include <immintrin.h>
#include "fixed_wrap.h"

__attribute__((target("avx2")))
static inline void lum_adaptive_interp_avx2(int16_t *excitation, int delay, int phase, const int16_t b30[31])
{
    __m256i coefficients[10];
    for (int tap = 0; tap < 10; ++tap) {
        const uint32_t lo = (uint16_t)b30[phase + 3 * tap];
        const uint32_t hi = (uint16_t)b30[3 - phase + 3 * tap];
        coefficients[tap] = _mm256_set1_epi32(lum_signed32(lo | (hi << 16)));
    }

    for (int base = 0; base < 40; base += 8) {
        const int16_t *center = excitation + base - delay;
        __m256i sums = _mm256_set1_epi32(16384);
        for (int tap = 0; tap < 10; ++tap) {
            const __m128i left = _mm_loadu_si128((const __m128i *)(center - tap));
            const __m128i right = _mm_loadu_si128((const __m128i *)(center + 1 + tap));
            const __m256i samples = _mm256_inserti128_si256(
                _mm256_castsi128_si256(_mm_unpacklo_epi16(left, right)), _mm_unpackhi_epi16(left, right), 1);
            sums = _mm256_add_epi32(sums, _mm256_madd_epi16(samples, coefficients[tap]));
        }
        const __m256i rounded = _mm256_srai_epi32(sums, 15);
        const __m128i pcm = _mm_packs_epi32(_mm256_castsi256_si128(rounded), _mm256_extracti128_si256(rounded, 1));
        /* The next block may read these freshly written values. */
        _mm_storeu_si128((__m128i *)(excitation + base), pcm);
    }
}
#endif

/* Pass the pinned b30 table and an interior pointer with 154 past words and
 * 40 writable words. If dispatch declines, leave the buffer untouched. */
static inline int lum_try_adaptive_interp(int16_t *excitation, int pitch, int fraction, const int16_t b30[31])
{
#if (defined(__i386__) || defined(__x86_64__)) && (defined(__GNUC__) || defined(__clang__))
    if (pitch < 19 || pitch > 144 || fraction < -1 || fraction > 1) return 0;
    const int delay = pitch + (fraction == 1);
    if (delay < 20 || delay > 144 || !__builtin_cpu_supports("avx2")) return 0;
    /* The rightmost load of a block ends at base+17-delay < base. */
    lum_adaptive_interp_avx2(excitation, delay, fraction == 1 ? 2 : -fraction, b30);
    return 1;
#else
    (void)excitation;
    (void)pitch;
    (void)fraction;
    (void)b30;
    return 0;
#endif
}
#endif
