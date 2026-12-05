#pragma once

#include <stdint.h>

typedef struct {
    uint64_t offered;
    uint64_t eligible;
    uint64_t would_skip;
    uint64_t failed_audit;
    uint64_t eligible_nonwinners;
} LumPulsePassCounts;

LumPulsePassCounts lum_fixed_pulse_pass_counts(void);

static inline int lum_pulse_pass_maxima(const int16_t correlation[40], int32_t maxima[3])
{
    for (int slot = 0; slot < 8; ++slot) {
        for (int track = 0; track < 5; ++track) {
            const int32_t value = correlation[slot * 5 + track];
            if (value < 0 || value > 8192) return 0;
            if (track < 3 && value > maxima[track]) maxima[track] = value;
        }
    }
    return 1;
}

/* The caller certifies a positive Gram floor, a positive incumbent energy
 * and normalized absolute correlations in [0, 8192]. */
static inline int lum_pulse_pass_cannot_win(int32_t lower, int32_t pair_corr, int32_t row_max, int32_t col_max,
                                            int32_t incumbent_square, int32_t incumbent_energy)
{
    const int32_t upper = pair_corr + row_max + col_max;
    /* At 32768 the stored correlation wraps to -32768, with the same square. */
    return (int64_t)upper * upper * incumbent_energy <= (int64_t)lower * incumbent_square;
}
