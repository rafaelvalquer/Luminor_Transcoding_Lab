/* SPDX-License-Identifier: GPL-3.0-or-later */
#include "adaptive_interp_avx2.h"

#include <limits.h>
#include <stdio.h>
#include <string.h>

extern int16_t b30[31];
void generateAdaptativeCodebookVector(int16_t *excitation, int16_t pitch, int16_t fraction);
void computeAdaptativeCodebookVector(int16_t *excitation, int16_t fraction, int16_t pitch);

enum { HISTORY = 154, SAMPLES = 40, WORDS = HISTORY + SAMPLES + 2 };

static void oracle(int16_t *excitation, int pitch, int fraction)
{
    const int delay = pitch + (fraction == 1);
    const int phase = fraction == 1 ? 2 : -fraction;
    for (int n = 0; n < SAMPLES; ++n) {
        int64_t sum = 0;
        /* Walk the 20 input positions from oldest to newest. */
        for (int k = -9; k <= 10; ++k) {
            int coefficient = k <= 0 ? phase - 3 * k : 3 * k - phase;
            sum += (int64_t)excitation[n - delay + k] * b30[coefficient];
        }
        sum += 16384;
        const int64_t rounded = sum / 32768 - (sum % 32768 < 0);
        excitation[n] = (int16_t)(rounded < INT16_MIN ? INT16_MIN : (rounded > INT16_MAX ? INT16_MAX : rounded));
    }
}

static void fill(int16_t *buffer, unsigned pattern, int pitch, int fraction, uint32_t seed)
{
    for (int i = 1; i < WORDS - 1; ++i) {
        seed = seed * UINT32_C(1664525) + UINT32_C(1013904223);
        switch (pattern) {
            case 0: buffer[i] = 0; break;
            case 1: buffer[i] = INT16_MIN; break;
            case 2: buffer[i] = INT16_MAX; break;
            case 3: buffer[i] = i % 2 ? INT16_MIN : INT16_MAX; break;
            case 4: buffer[i] = (int16_t)(i % 9 - 4); break;
            default: buffer[i] = (int16_t)((int32_t)(seed >> 16) - 32768); break;
        }
    }
    const int delay = pitch + (fraction == 1);
    const int phase = fraction == 1 ? 2 : -fraction;
    if (pattern >= 6) {
        /* Align signs with all taps at the first output to force saturation. */
        for (int k = -9; k <= 10; ++k) {
            int coefficient = k <= 0 ? phase - 3 * k : 3 * k - phase;
            buffer[1 + HISTORY - delay + k] = (b30[coefficient] >= 0) == (pattern == 6) ? INT16_MAX : INT16_MIN;
        }
    }
    buffer[0] = 12345;
    buffer[WORDS - 1] = -12345;
}

static int test_case(int pitch, int fraction, unsigned pattern, uint32_t seed, int has_avx2)
{
    int16_t scalar[WORDS], encoder[WORDS], decoder[WORDS], dispatched[WORDS];
    fill(scalar, pattern, pitch, fraction, seed);
    memcpy(encoder, scalar, sizeof(encoder));
    memcpy(decoder, scalar, sizeof(decoder));
    memcpy(dispatched, scalar, sizeof(dispatched));
    const int delay = pitch + (fraction == 1);
    for (int block = 0; block < 4; ++block) {
        if (block != 0) {
            memmove(scalar + 1, scalar + 1 + SAMPLES, HISTORY * sizeof(*scalar));
            memmove(encoder + 1, encoder + 1 + SAMPLES, HISTORY * sizeof(*encoder));
            memmove(decoder + 1, decoder + 1 + SAMPLES, HISTORY * sizeof(*decoder));
            memmove(dispatched + 1, dispatched + 1 + SAMPLES, HISTORY * sizeof(*dispatched));
        }
        oracle(scalar + 1 + HISTORY, pitch, fraction);
        generateAdaptativeCodebookVector(encoder + 1 + HISTORY, (int16_t)pitch, (int16_t)fraction);
        computeAdaptativeCodebookVector(decoder + 1 + HISTORY, (int16_t)fraction, (int16_t)pitch);
        const int used = lum_try_adaptive_interp(dispatched + 1 + HISTORY, pitch, fraction, b30);
        if (!used) oracle(dispatched + 1 + HISTORY, pitch, fraction);
        if (used != (has_avx2 && delay >= 20 && delay <= 144) || memcmp(scalar, encoder, sizeof(scalar))
                || memcmp(scalar, decoder, sizeof(scalar)) || memcmp(scalar, dispatched, sizeof(scalar))) {
            fprintf(stderr, "Adaptive interpolation mismatch at pitch %d fraction %d pattern %u subframe %d\n",
                pitch, fraction, pattern, block);
            return 0;
        }
    }
    return 1;
}

int main(void)
{
    int has_avx2 = 0;
#if (defined(__i386__) || defined(__x86_64__)) && (defined(__GNUC__) || defined(__clang__))
    has_avx2 = __builtin_cpu_supports("avx2") != 0;
#endif
    uint32_t seed = UINT32_C(1357911);
    for (int pitch = 19; pitch <= 144; ++pitch) {
        for (int fraction = -1; fraction <= 1; ++fraction) {
            for (unsigned pattern = 0; pattern < 8; ++pattern) {
                seed = seed * UINT32_C(1664525) + UINT32_C(1013904223);
                if (!test_case(pitch, fraction, pattern, seed, has_avx2)) return 1;
            }
        }
    }
    int16_t untouched[WORDS] = {12345};
    int16_t original[WORDS];
    memcpy(original, untouched, sizeof(original));
    int16_t *output = untouched + 1 + HISTORY;
    if (lum_try_adaptive_interp(output, INT_MAX, 1, b30) || lum_try_adaptive_interp(output, INT_MIN, 0, b30)
            || lum_try_adaptive_interp(output, 20, -2, b30) || lum_try_adaptive_interp(output, 20, 2, b30)
            || memcmp(untouched, original, sizeof(untouched))) return 1;
    printf("PASS adaptive interpolation: %s, all pitch/fraction combinations and recurrent subframes\n",
        has_avx2 ? "AVX2 and scalar fallback" : "scalar fallback");
    return 0;
}
