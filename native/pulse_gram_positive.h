#pragma once

#include "pulse_top2.h"

/* The stored diagonals and signed cross terms round independently. A
 * combination of up to four distinct positions has at most ten such terms.
 * Its first occupied sample has magnitude abs(first), regardless of signs.
 * Bound the absolute sum of terms too, so every ADD32 grouping is in range. */
static inline int32_t lum_pulse_gram_energy_floor(uint64_t total, int16_t first, unsigned scaling)
{
    if (scaling > 3 || total > INT32_MAX) return 0;
    const uint64_t doubled_diag = total & ~UINT64_C(1);
    if ((total >> 1) > UINT64_C(0x6666666) &&
        doubled_diag + UINT64_C(0x3333333) > INT32_MAX) return 0;

    const uint32_t first_square = (uint32_t)((int32_t)first * first);
    const uint64_t divisor = UINT64_C(1) << scaling;
    const int32_t floor = (int32_t)(first_square >> (scaling + 1)) - 10;
    return floor > 0 && ((8 * total + divisor - 1) >> scaling) <= INT32_MAX - 10 ? floor : 0;
}

static inline int lum_pulse_gram_energy_positive(uint64_t total, int16_t first, unsigned scaling)
{
    return lum_pulse_gram_energy_floor(total, first, scaling) > 0;
}

/* A missing first-stage peak stores index 0, which could duplicate another
 * pulse. All tracks are disjoint when each peak is an actual track member. */
static inline int lum_pulse_gram_tracks_ready(const LumPulsePair track_peaks[3])
{
    return track_peaks[0].candidates[1].correlation >= 0 &&
           track_peaks[1].candidates[1].correlation >= 0 &&
           track_peaks[2].candidates[1].correlation >= 0;
}
