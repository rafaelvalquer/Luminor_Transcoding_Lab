#include "postfilter_residual_avx2.h"

#include <limits.h>
#include <stdio.h>

static int16_t sample(uint32_t *state)
{
    *state = *state * UINT32_C(1664525) + UINT32_C(1013904223);
    return (int16_t)((int32_t)(*state >> 16) - 32768);
}

static int32_t floor_shift(uint32_t bits, unsigned n)
{
    return (int32_t)((bits ^ UINT32_C(0x80000000)) >> n) - (int32_t)(UINT32_C(0x80000000) >> n);
}

int main(void)
{
    if (!__builtin_cpu_supports("avx2")) {
        puts("SKIP postfilter residual: AVX2 unavailable");
        return 0;
    }
    uint32_t seed = UINT32_C(425778);
    int16_t coefficients[10], speech[50], residual[40], scaled[40];
    for (int trial = 0; trial < 10000; ++trial) {
        for (int i = 0; i < 50; ++i) speech[i] = trial ? sample(&seed) : INT16_MIN;
        for (int i = 0; i < 10; ++i) coefficients[i] = trial ? sample(&seed) : INT16_MIN;
        lum_postfilter_residual_avx2(speech + 10, coefficients, residual, scaled);
        for (int i = 0; i < 40; ++i) {
            uint32_t sum = (uint32_t)(4096 * (int32_t)speech[i + 10]);
            for (int j = 0; j < 10; ++j) sum += (uint32_t)((int32_t)coefficients[j] * speech[i + 9 - j]);
            int32_t out = floor_shift(sum + 2048, 12);
            if (out < INT16_MIN) out = INT16_MIN;
            if (out > INT16_MAX) out = INT16_MAX;
            if (residual[i] != out || scaled[i] != floor_shift((uint32_t)(out + 2), 2)) {
                fprintf(stderr, "residual mismatch at block %d sample %d\n", trial, i);
                return 1;
            }
        }
    }
    puts("PASS postfilter residual: 10000 subframes with full-range fixed-point inputs");
    return 0;
}
