#pragma once

#include "fixed_wrap.h"

enum { LUM_PHI_SIZE = 40, LUM_PHI_TRACKS = 5, LUM_PHI_TRACK_LENGTH = 8 };

/* Each off-diagonal is a prefix correlation at a fixed lag. Store both
 * symmetric entries immediately after scaling and applying the signs. */
static inline __attribute__((always_inline)) void lum_fused_phi_with_blocks(
    const int16_t *impulse, const int *sign, unsigned scaling, int32_t phi[LUM_PHI_SIZE][LUM_PHI_SIZE],
    int32_t (*blocks)[LUM_PHI_TRACK_LENGTH][LUM_PHI_TRACK_LENGTH]) {
    for (int lag = 1; lag < LUM_PHI_SIZE; ++lag) {
        const int residue = lag % LUM_PHI_TRACKS;
        if (residue == 0) continue;
        const int pack_forward = blocks && residue == 1;
        const int pack_reverse = blocks && residue == LUM_PHI_TRACKS - 1;
        int32_t sum = 0;
        for (int k = 0; k < LUM_PHI_SIZE - lag; ++k) {
            sum = lum_wrap_mac32(sum, impulse[k], impulse[k + lag]);
            const int row = LUM_PHI_SIZE - 1 - k;
            const int column = row - lag;
            const int32_t scaled = scaling ? lum_floor_shift32(sum, scaling) : sum;
            const int32_t signed_value = lum_wrap_mac32(0, scaled, sign[row] * sign[column]);
            phi[row][column] = signed_value;
            phi[column][row] = signed_value;
            /* For (0,1) and (1,2), the track of the first pulse identifies the block.
             * Decide the orientation by the lag residue before the diagonal loop. */
            if (pack_forward && column % LUM_PHI_TRACKS < 2) {
                blocks[column % LUM_PHI_TRACKS][column / LUM_PHI_TRACKS][row / LUM_PHI_TRACKS] = signed_value;
            } else if (pack_reverse && row % LUM_PHI_TRACKS < 2) {
                blocks[row % LUM_PHI_TRACKS][row / LUM_PHI_TRACKS][column / LUM_PHI_TRACKS] = signed_value;
            }
        }
    }
}

static inline void lum_fused_phi_diagonals(const int16_t *impulse, const int *sign,
                                          unsigned scaling, int32_t phi[LUM_PHI_SIZE][LUM_PHI_SIZE]) {
    lum_fused_phi_with_blocks(impulse, sign, scaling, phi, 0);
}
