/* SPDX-License-Identifier: GPL-3.0-or-later */
#include "postfilter_agc_avx2.h"

#include <limits.h>
#include <stdio.h>
#include <string.h>

static int16_t low_word(int32_t value)
{
    const uint16_t bits = (uint16_t)value;
    return (int16_t)(bits <= INT16_MAX ? bits : (int32_t)bits - 65536);
}

static int32_t floor_div(int32_t value, int32_t divisor)
{
    return value / divisor - (value % divisor < 0);
}

static void oracle(const int16_t input[LUM_AGC_SAMPLES][LUM_AGC_LANES],
    const int16_t scaling[LUM_AGC_LANES], uint8_t energy_mask, int16_t previous[LUM_AGC_LANES],
    int16_t output[LUM_AGC_SAMPLES][LUM_AGC_LANES])
{
    for (int lane = 0; lane < LUM_AGC_LANES; ++lane) {
        const int enabled = (energy_mask & (1u << lane)) != 0;
        int16_t gain = enabled ? previous[lane] : 0;
        for (int i = 0; i < LUM_AGC_SAMPLES; ++i) {
            const int16_t sample = input[i][lane];
            if (enabled) {
                gain = low_word(scaling[lane] + floor_div((int32_t)gain * 29491 + 16384, 32768));
                output[i][lane] = low_word(floor_div((int32_t)gain * sample, 4096));
            } else {
                output[i][lane] = sample;
            }
        }
        previous[lane] = gain;
    }
}

static int check(const int16_t input[LUM_AGC_SAMPLES][LUM_AGC_LANES],
    const int16_t scaling[LUM_AGC_LANES], uint8_t mask, const int16_t initial[LUM_AGC_LANES], unsigned trial)
{
    int16_t scalar[LUM_AGC_SAMPLES][LUM_AGC_LANES], simd[LUM_AGC_SAMPLES][LUM_AGC_LANES];
    int16_t expected_gain[LUM_AGC_LANES], actual_gain[LUM_AGC_LANES];
    memcpy(expected_gain, initial, sizeof(expected_gain));
    memcpy(actual_gain, initial, sizeof(actual_gain));
    oracle(input, scaling, mask, expected_gain, scalar);
    lum_postfilter_agc_avx2(input, scaling, mask, actual_gain, simd);
    for (int lane = 0; lane < LUM_AGC_LANES; ++lane) {
        for (int i = 0; i < LUM_AGC_SAMPLES; ++i) {
            if (scalar[i][lane] != simd[i][lane]) {
                fprintf(stderr, "AGC PCM mismatch in trial %u lane %d sample %d: %d / %d\n",
                    trial, lane, i, scalar[i][lane], simd[i][lane]);
                return 0;
            }
        }
        if (expected_gain[lane] != actual_gain[lane]) {
            fprintf(stderr, "AGC gain mismatch in trial %u lane %d: %d / %d\n",
                trial, lane, expected_gain[lane], actual_gain[lane]);
            return 0;
        }
    }
    return 1;
}

static int16_t random_word(uint32_t *seed)
{
    *seed = *seed * UINT32_C(1664525) + UINT32_C(1013904223);
    return low_word((int32_t)(*seed >> 16));
}

int main(void)
{
    if (!__builtin_cpu_supports("avx2")) {
        puts("SKIP postfilter AGC: AVX2 unavailable");
        return 0;
    }
    static const int16_t edge[] = {INT16_MIN, INT16_MAX, -4097, -4096, -4095, -1, 0, 1, 4095, 4096};
    const unsigned edge_count = sizeof(edge) / sizeof(*edge);
    int16_t input[LUM_AGC_SAMPLES][LUM_AGC_LANES], scaling[LUM_AGC_LANES], initial[LUM_AGC_LANES];
    unsigned trial = 0;
    for (int first = INT16_MIN; first <= INT16_MAX; first += LUM_AGC_LANES) {
        for (int lane = 0; lane < LUM_AGC_LANES; ++lane) {
            initial[lane] = (int16_t)(first + lane);
            scaling[lane] = edge[((unsigned)lane + trial) % edge_count];
            for (int i = 0; i < LUM_AGC_SAMPLES; ++i) {
                input[i][lane] = edge[((unsigned)i + lane) % edge_count];
            }
        }
        if (!check(input, scaling, UINT8_MAX, initial, trial++)) return 1;
    }

    uint32_t seed = UINT32_C(0x729a9c);
    for (unsigned block = 0; block < 4096; ++block) {
        for (int lane = 0; lane < LUM_AGC_LANES; ++lane) {
            initial[lane] = random_word(&seed);
            scaling[lane] = random_word(&seed);
            for (int i = 0; i < LUM_AGC_SAMPLES; ++i) input[i][lane] = random_word(&seed);
        }
        if (!check(input, scaling, (uint8_t)block, initial, trial++)) return 1;
    }
    printf("PASS postfilter AGC: %u eight-lane groups, every initial gain and bypass mask\n", trial);
    return 0;
}
