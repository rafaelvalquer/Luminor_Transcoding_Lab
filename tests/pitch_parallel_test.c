#include "pitch_candidate_parallel.h"

#include <stdio.h>

static uint32_t next_random(uint32_t *state)
{
    *state ^= *state << 13;
    *state ^= *state >> 17;
    *state ^= *state << 5;
    return *state;
}

static int32_t reference(uint16_t *index, const int16_t *signal, int low, int high, int stride)
{
    int32_t best = INT32_MIN;
    for (int lag = low; lag <= high; lag += stride) {
        int64_t wide = 0;
        for (int i = 0; i < 80; i += 2) wide += (int32_t)signal[i] * signal[i - lag];
        const uint32_t bits = (uint32_t)wide;
        const int32_t value = (int32_t)(bits <= INT32_MAX ? (int64_t)bits : (int64_t)bits - 4294967296LL);
        if (value > best) { best = value; *index = (uint16_t)lag; }
    }
    return best;
}

int main(void)
{
    static const int ranges[][3] = {{20, 39, 1}, {40, 79, 1}, {80, 143, 2},
                                    {20, 20, 1}, {0, 143, 1}, {1, 143, 2}};
    int32_t (*const kernels[])(uint16_t *, const int16_t *, int, int, int) = {
        pitch_search_avx2, pitch_search_avx2_madd, pitch_search_vl128, pitch_search_vl256, pitch_search_bw512,
    };
    const char *const names[] = {"avx2", "avx2-madd", "vl128", "vl256", "bw512"};
    const int available[] = {!!__builtin_cpu_supports("avx2"), !!__builtin_cpu_supports("avx2"), pitch_has_avx512(),
                             pitch_has_avx512(), pitch_has_avx512()};
    for (unsigned kernel = 0; kernel < sizeof(kernels) / sizeof(kernels[0]); ++kernel) {
        if (!available[kernel]) {
            printf("SKIP %s unavailable\n", names[kernel]);
            continue;
        }
        uint32_t random = 174;
        for (int trial = 0; trial < 4096; ++trial) {
            int16_t data[143 + 80] = {0};
            for (unsigned i = 0; i < sizeof(data) / sizeof(data[0]); ++i) {
                if (trial == 1) data[i] = INT16_MIN;
                if (trial == 2) data[i] = INT16_MAX;
                if (trial > 3) data[i] = (int16_t)((int)(next_random(&random) >> 16) - 32768);
            }
            if (trial == 3) {
                data[143] = data[145] = INT16_MIN;
                data[123] = data[125] = INT16_MIN;
            }
            for (unsigned range = 0; range < sizeof(ranges) / sizeof(ranges[0]); ++range) {
                const int *r = ranges[range];
                uint16_t expected_index = UINT16_MAX, actual_index = UINT16_MAX;
                const int32_t expected = reference(&expected_index, data + 143, r[0], r[1], r[2]);
                const int32_t actual = kernels[kernel](&actual_index, data + 143, r[0], r[1], r[2]);
                if (actual != expected || actual_index != expected_index) {
                    fprintf(stderr, "%s trial %d range %u: %d/%u != %d/%u\n", names[kernel], trial, range,
                            actual, (unsigned)actual_index, expected, (unsigned)expected_index);
                    return 1;
                }
            }
        }
        printf("PASS %s: 24576 range searches\n", names[kernel]);
    }
    return 0;
}
