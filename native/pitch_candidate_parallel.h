#ifndef LUMINOR_PITCH_CANDIDATE_PARALLEL_H
#define LUMINOR_PITCH_CANDIDATE_PARALLEL_H

#include <immintrin.h>
#include <stdint.h>
#include <string.h>

/* The pinned codec adds signed products modulo 2^32. Preserve the bit pattern
 * before doing the signed comparison. Each lane computes one delay. */
static inline int32_t pitch_scalar_correlation(const int16_t *signal, int lag)
{
    uint32_t sum = 0;
    for (int t = 0; t < 80; t += 2) {
        sum += (uint32_t)((int32_t)signal[t] * signal[t - lag]);
    }
    int32_t result;
    memcpy(&result, &sum, sizeof(result));
    return result;
}

static inline unsigned pitch_load_mask(int count, int stride)
{
    const unsigned bits = UINT32_MAX >> (32 - count * stride);
    return stride == 2 ? bits & UINT32_C(0x55555555) : bits;
}

__attribute__((target("avx2")))
static inline __m256i pitch_load_avx2(const int16_t *p, int stride, unsigned mask)
{
    (void)mask;
    if (stride == 1) {
        return _mm256_cvtepi16_epi32(_mm_loadu_si128((const __m128i *)p));
    }
    const __m256i words = _mm256_loadu_si256((const __m256i *)p);
    return _mm256_srai_epi32(_mm256_slli_epi32(words, 16), 16);
}

__attribute__((target("avx512f,avx512bw,avx512vl")))
static inline __m128i pitch_load_vl128(const int16_t *p, int stride, unsigned mask)
{
    const __m128i words = _mm_maskz_loadu_epi16((__mmask8)mask, p);
    if (stride == 1) return _mm_cvtepi16_epi32(words);
    return _mm_srai_epi32(_mm_slli_epi32(words, 16), 16);
}

__attribute__((target("avx512f,avx512bw,avx512vl")))
static inline __m256i pitch_load_vl256(const int16_t *p, int stride, unsigned mask)
{
    if (stride == 1) {
        return _mm256_cvtepi16_epi32(_mm_maskz_loadu_epi16((__mmask8)mask, p));
    }
    const __m256i words = _mm256_maskz_loadu_epi16((__mmask16)mask, p);
    return _mm256_srai_epi32(_mm256_slli_epi32(words, 16), 16);
}

__attribute__((target("avx512f,avx512bw,avx512vl")))
static inline __m512i pitch_load_bw512(const int16_t *p, int stride, unsigned mask)
{
    if (stride == 1) {
        return _mm512_cvtepi16_epi32(_mm256_maskz_loadu_epi16((__mmask16)mask, p));
    }
    const __m512i words = _mm512_maskz_loadu_epi16((__mmask32)mask, p);
    return _mm512_srai_epi32(_mm512_slli_epi32(words, 16), 16);
}

/* Block four even time positions into independent accumulators. A block's
 * loads walk memory forward, so read its results backward to visit delays in
 * upstream order. A partial AVX2 block uses scalar code. */
#define PITCH_SEARCH(NAME, ISA, PREFIX, VEC, LANES, LOAD, MASKED)                      \
__attribute__((target(ISA)))                                                        \
static int32_t NAME(uint16_t *index, const int16_t *signal, int low, int high,        \
                    int stride)                                                    \
{                                                                                  \
    int32_t best = INT32_MIN;                                                       \
    int lag = low;                                                                 \
    for (; lag <= high; ) {                                                        \
        const int remaining = (high - lag) / stride + 1;                             \
        const int count = remaining < LANES ? remaining : LANES;                    \
        if (!MASKED && count < LANES) break;                                        \
        const int16_t *delayed = signal - (lag + (count - 1) * stride);              \
        const unsigned mask = MASKED ? pitch_load_mask(count, stride) : 0;          \
        VEC a = PREFIX##_set1_epi32(0), b = a, c = a, d = a;                         \
        for (int t = 0; t < 80; t += 8) {                                            \
            a = PREFIX##_add_epi32(a, PREFIX##_mullo_epi32(                          \
                PREFIX##_set1_epi32(signal[t]), LOAD(delayed + t, stride, mask)));   \
            b = PREFIX##_add_epi32(b, PREFIX##_mullo_epi32(                          \
                PREFIX##_set1_epi32(signal[t + 2]), LOAD(delayed + t + 2, stride, mask))); \
            c = PREFIX##_add_epi32(c, PREFIX##_mullo_epi32(                          \
                PREFIX##_set1_epi32(signal[t + 4]), LOAD(delayed + t + 4, stride, mask))); \
            d = PREFIX##_add_epi32(d, PREFIX##_mullo_epi32(                          \
                PREFIX##_set1_epi32(signal[t + 6]), LOAD(delayed + t + 6, stride, mask))); \
        }                                                                          \
        int32_t values[LANES];                                                      \
        PITCH_STORE(PREFIX, VEC, values, PREFIX##_add_epi32(                          \
            PREFIX##_add_epi32(a, b), PREFIX##_add_epi32(c, d)));                     \
        for (int lane = count - 1; lane >= 0; --lane, lag += stride) {                \
            if (values[lane] > best) { best = values[lane]; *index = (uint16_t)lag; } \
        }                                                                          \
    }                                                                              \
    for (; lag <= high; lag += stride) {                                            \
        const int32_t value = pitch_scalar_correlation(signal, lag);                \
        if (value > best) { best = value; *index = (uint16_t)lag; }                   \
    }                                                                              \
    return best;                                                                   \
}

#define PITCH_STORE(PREFIX, VEC, DEST, VALUE) PITCH_STORE_##PREFIX(VEC, DEST, VALUE)
#define PITCH_STORE__mm(VEC, DEST, VALUE) _mm_storeu_si128((VEC *)(DEST), VALUE)
#define PITCH_STORE__mm256(VEC, DEST, VALUE) _mm256_storeu_si256((VEC *)(DEST), VALUE)
#define PITCH_STORE__mm512(VEC, DEST, VALUE) _mm512_storeu_si512(DEST, VALUE)

PITCH_SEARCH(pitch_search_avx2, "avx2", _mm256, __m256i, 8, pitch_load_avx2, 0)
PITCH_SEARCH(pitch_search_vl128, "avx512f,avx512bw,avx512vl", _mm, __m128i, 4, pitch_load_vl128, 1)
PITCH_SEARCH(pitch_search_vl256, "avx512f,avx512bw,avx512vl", _mm256, __m256i, 8, pitch_load_vl256, 1)
PITCH_SEARCH(pitch_search_bw512, "avx512f,avx512bw,avx512vl", _mm512, __m512i, 16, pitch_load_bw512, 1)

#undef PITCH_STORE__mm512
#undef PITCH_STORE__mm256
#undef PITCH_STORE__mm
#undef PITCH_STORE
#undef PITCH_SEARCH

__attribute__((target("avx2"), always_inline))
static inline __m256i pitch_madd_pairs(const int16_t *p, int stride)
{
    if (stride == 1) {
        const __m128i first = _mm_loadu_si128((const __m128i *)p);
        const __m128i second = _mm_loadu_si128((const __m128i *)(p + 2));
        return _mm256_set_m128i(_mm_unpackhi_epi16(first, second), _mm_unpacklo_epi16(first, second));
    }
    const __m256i first = _mm256_loadu_si256((const __m256i *)p);
    const __m256i second = _mm256_loadu_si256((const __m256i *)(p + 2));
    return _mm256_blend_epi16(first, _mm256_slli_epi32(second, 16), 0xaa);
}

__attribute__((target("avx2"), always_inline))
static inline __m256i pitch_madd_block(const int16_t *p, const int32_t taps[20], int stride)
{
    __m256i a = _mm256_setzero_si256(), b = a;
    for (int t = 0; t < 20; t += 2) {
        a = _mm256_add_epi32(a, _mm256_madd_epi16(_mm256_set1_epi32(taps[t]),
                                                  pitch_madd_pairs(p + 4 * t, stride)));
        b = _mm256_add_epi32(b, _mm256_madd_epi16(_mm256_set1_epi32(taps[t + 1]),
                                                  pitch_madd_pairs(p + 4 * t + 4, stride)));
    }
    return _mm256_add_epi32(a, b);
}

/* A lane adds two products of even time positions. VPMADDWD and VPADDD
 * implement the same modulo-2^32 result even for four INT16_MIN operands. */
__attribute__((target("avx2")))
static int32_t pitch_search_avx2_madd(uint16_t *index, const int16_t *signal, int low, int high, int stride)
{
    int32_t taps[20];
    for (int t = 0; t < 20; ++t) {
        const uint32_t pair = (uint16_t)signal[4 * t] | ((uint32_t)(uint16_t)signal[4 * t + 2] << 16);
        memcpy(&taps[t], &pair, sizeof(pair));
    }
    int32_t best = INT32_MIN;
    int lag = low;
    for (; lag + 7 * stride <= high;) {
        const int16_t *delayed = signal - (lag + 7 * stride);
        const __m256i correlations = stride == 1 ? pitch_madd_block(delayed, taps, 1) :
                                                   pitch_madd_block(delayed, taps, 2);
        int32_t values[8];
        _mm256_storeu_si256((__m256i *)values, correlations);
        for (int lane = 7; lane >= 0; --lane, lag += stride) {
            if (values[lane] > best) { best = values[lane]; *index = (uint16_t)lag; }
        }
    }
    for (; lag <= high; lag += stride) {
        const int32_t value = pitch_scalar_correlation(signal, lag);
        if (value > best) { best = value; *index = (uint16_t)lag; }
    }
    return best;
}

static inline int pitch_has_avx512(void)
{
    return __builtin_cpu_supports("avx512f") && __builtin_cpu_supports("avx512bw") &&
           __builtin_cpu_supports("avx512vl");
}

#endif
