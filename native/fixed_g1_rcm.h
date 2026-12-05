#pragma once

#include "fixed_wrap.h"
#include <stdbool.h>

enum {
    LUM_RCM_SUBFRAME = 40,
    LUM_RCM_TRACKS = 4,
    LUM_RCM_MIN_KEEP = 2,
    LUM_RCM_DEFAULT_KEEP = 4,
    LUM_RCM_MAX_KEEP = 5
};

typedef struct {
    int position;
    int32_t square, energy;
} LumRcmPulse;

static inline bool lum_rcm_better(int32_t square, int32_t energy, int32_t best_square, int32_t best_energy) {
    return (int64_t)square * best_energy > (int64_t)best_square * energy;
}

/* The fourth logical track combines physical tracks 3 and 4. The caller
 * can keep the Annex A search on degenerate energies. Output is unchanged on failure. */
static inline bool lum_fixed_g1_rcm(const int16_t correlation[LUM_RCM_SUBFRAME],
                                    const int32_t phi[LUM_RCM_SUBFRAME][LUM_RCM_SUBFRAME],
                                    int selected[LUM_RCM_TRACKS], int keep) {
    if (keep < LUM_RCM_MIN_KEEP || keep > LUM_RCM_MAX_KEEP) return false;
    LumRcmPulse top[LUM_RCM_TRACKS][LUM_RCM_MAX_KEEP];
    int count[LUM_RCM_TRACKS] = {0};
    LumRcmPulse pivot = {0, -1, 1};
    int pivot_track = 0;
    for (int i = 0; i < LUM_RCM_SUBFRAME; ++i) {
        const int physical = i % 5;
        const int track = physical < 3 ? physical : 3;
        const int32_t d = correlation[i];
        const LumRcmPulse pulse = {i, d * d, phi[i][i]};
        if (pulse.energy <= 0) return false;
        if (lum_rcm_better(pulse.square, pulse.energy, pivot.square, pivot.energy)) {
            pivot = pulse;
            pivot_track = track;
        }

        /* Strict updates retain ascending sample position on singleton ties. */
        int rank = count[track];
        if (rank == keep) {
            --rank;
            const LumRcmPulse last = top[track][rank];
            if (!lum_rcm_better(pulse.square, pulse.energy, last.square, last.energy)) continue;
        } else {
            ++count[track];
        }
        while (rank > 0) {
            const LumRcmPulse previous = top[track][rank - 1];
            if (!lum_rcm_better(pulse.square, pulse.energy, previous.square, previous.energy)) break;
            top[track][rank] = previous;
            --rank;
        }
        top[track][rank] = pulse;
    }

    int free_track[LUM_RCM_TRACKS - 1];
    int positions[LUM_RCM_TRACKS - 1][LUM_RCM_MAX_KEEP];
    uint32_t with_pivot[LUM_RCM_TRACKS - 1][LUM_RCM_MAX_KEEP];
    int free_count = 0;
    for (int track = 0; track < LUM_RCM_TRACKS; ++track) {
        if (track == pivot_track) continue;
        free_track[free_count] = track;
        for (int rank = 0; rank < keep; ++rank) {
            const LumRcmPulse pulse = top[track][rank];
            positions[free_count][rank] = pulse.position;
            with_pivot[free_count][rank] = (uint32_t)pulse.energy + (uint32_t)phi[pivot.position][pulse.position];
        }
        ++free_count;
    }

    int winner[LUM_RCM_TRACKS - 1] = {0};
    int32_t best_square = -1, best_energy = 1;
    for (int a = 0; a < keep; ++a) {
        const int pa = positions[0][a];
        const uint32_t ea = (uint32_t)pivot.energy + with_pivot[0][a];
        const int32_t ca = (int32_t)correlation[pivot.position] + correlation[pa];
        for (int b = 0; b < keep; ++b) {
            const int pb = positions[1][b];
            const uint32_t eb = ea + with_pivot[1][b] + (uint32_t)phi[pa][pb];
            const int32_t cb = ca + correlation[pb];
            for (int c = 0; c < keep; ++c) {
                const int pc = positions[2][c];
                const int32_t energy = lum_signed32(eb + with_pivot[2][c] +
                    (uint32_t)phi[pa][pc] + (uint32_t)phi[pb][pc]);
                if (energy <= 0) return false;
                const uint16_t bits = (uint16_t)(cb + correlation[pc]);
                const int32_t corr = bits <= INT16_MAX ? bits : (int32_t)bits - 65536;
                const int32_t square = corr * corr;
                if (lum_rcm_better(square, energy, best_square, best_energy)) {
                    best_square = square;
                    best_energy = energy;
                    winner[0] = pa;
                    winner[1] = pb;
                    winner[2] = pc;
                }
            }
        }
    }
    selected[pivot_track] = pivot.position;
    for (int i = 0; i < LUM_RCM_TRACKS - 1; ++i) selected[free_track[i]] = winner[i];
    return true;
}
