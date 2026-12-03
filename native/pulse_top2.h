#pragma once

#include <stdint.h>

enum { LUM_PULSE_TRACKS = 5, LUM_PULSES_PER_TRACK = 8 };

typedef struct {
    int index;
    int16_t correlation;
} LumPulse;

typedef struct {
    LumPulse candidates[2];
} LumPulsePair;

/* The upstream first-stage tracks start at 2, 3 or 4. Its two scans
 * retain the first match on ties and use (index 0, correlation -1)
 * as the fallback when a scan has no candidate. */
static inline LumPulsePair lum_pulse_top_two(const int16_t *correlation, int track) {
    LumPulsePair best = {{{0, -1}, {0, -1}}};
    for (int slot = 0; slot < LUM_PULSES_PER_TRACK; ++slot) {
        const int index = track + slot * LUM_PULSE_TRACKS;
        const int16_t value = correlation[index];
        if (value > best.candidates[0].correlation) {
            best.candidates[1] = best.candidates[0];
            best.candidates[0] = (LumPulse){index, value};
        } else if (value > best.candidates[1].correlation) {
            best.candidates[1] = (LumPulse){index, value};
        }
    }
    return best;
}
