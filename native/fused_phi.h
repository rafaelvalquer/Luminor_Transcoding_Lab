#pragma once

#include "fixed_wrap.h"

enum { LUM_PHI_SIZE = 40, LUM_PHI_TRACKS = 5 };

/* Each off-diagonal is a prefix correlation at a fixed lag. Store both
 * symmetric entries immediately after scaling and applying the signs. */
static inline void lum_fused_phi_diagonals(const int16_t *impulse, const int *sign,
                                          unsigned scaling, int32_t phi[LUM_PHI_SIZE][LUM_PHI_SIZE]) {
    for (int lag = 1; lag < LUM_PHI_SIZE; ++lag) {
        if (lag % LUM_PHI_TRACKS == 0) continue;
        int32_t sum = 0;
        for (int k = 0; k < LUM_PHI_SIZE - lag; ++k) {
            sum = lum_wrap_mac32(sum, impulse[k], impulse[k + lag]);
            const int row = LUM_PHI_SIZE - 1 - k;
            const int column = row - lag;
            const int32_t scaled = scaling ? lum_floor_shift32(sum, scaling) : sum;
            const int32_t signed_value = lum_wrap_mac32(0, scaled, sign[row] * sign[column]);
            phi[row][column] = signed_value;
            phi[column][row] = signed_value;
        }
    }
}
