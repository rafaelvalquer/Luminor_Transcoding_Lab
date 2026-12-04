#ifndef LUMINOR_DECODER_SYNTHESIS_PAIRS_AVX2_H
#define LUMINOR_DECODER_SYNTHESIS_PAIRS_AVX2_H

#include <immintrin.h>
#include <stdint.h>

__attribute__((target("avx2")))
static inline __m256i lum_synthesis_zip(__m128i newer, __m128i older)
{
    return _mm256_inserti128_si256(_mm256_castsi128_si256(_mm_unpacklo_epi16(newer, older)),
                                  _mm_unpackhi_epi16(newer, older), 1);
}

/* Each 32-bit lane holds two adjacent samples of one channel. An adjacent
 * sample pair can be reused by five output samples as it moves through the
 * ten-tap history. VPMADDWD's exceptional overflow (two INT16_MIN squares)
 * wraps to INT32_MIN, which is also their sum modulo 2^32. */
__attribute__((target("avx2")))
static inline void lum_synthesis_pairs(const int16_t excitation[40][8], const int16_t lpc[10][8],
                                      int16_t reconstructed[50][8])
{
    __m256i coefficients[5], history[50];
    for (int pair = 0; pair < 5; ++pair) {
        const __m128i first = _mm_loadu_si128((const __m128i *)lpc[2 * pair]);
        const __m128i second = _mm_loadu_si128((const __m128i *)lpc[2 * pair + 1]);
        coefficients[pair] = lum_synthesis_zip(first, second);
    }
    __m128i previous = _mm_loadu_si128((const __m128i *)reconstructed[0]);
    for (int index = 1; index < 10; ++index) {
        const __m128i newer = _mm_loadu_si128((const __m128i *)reconstructed[index]);
        history[index] = lum_synthesis_zip(newer, previous);
        previous = newer;
    }

    const __m256i rounding = _mm256_set1_epi32(2048);
    for (int sample = 0; sample < 40; ++sample) {
        const __m128i input = _mm_loadu_si128((const __m128i *)excitation[sample]);
        __m256i accumulator = _mm256_add_epi32(_mm256_slli_epi32(_mm256_cvtepi16_epi32(input), 12), rounding);
        for (int pair = 0; pair < 5; ++pair) {
            const __m256i product = _mm256_madd_epi16(coefficients[pair], history[9 + sample - 2 * pair]);
            accumulator = _mm256_sub_epi32(accumulator, product);
        }
        const __m256i shifted = _mm256_srai_epi32(accumulator, 12);
        const __m128i output = _mm_packs_epi32(_mm256_castsi256_si128(shifted), _mm256_extracti128_si256(shifted, 1));
        _mm_storeu_si128((__m128i *)reconstructed[10 + sample], output);
        history[10 + sample] = lum_synthesis_zip(output, previous);
        previous = output;
    }
}

#endif
