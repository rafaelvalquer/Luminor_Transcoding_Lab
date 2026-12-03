#pragma once

#include "fixed_wrap.h"
#include <stddef.h>

enum { LUM_PHI_SIZE = 40, LUM_PHI_TRACKS = 5, LUM_PHI_TRACK_LENGTH = 8,
       LUM_PHI_BLOCKS = 9, LUM_PHI_ZERO_SLOT = LUM_PHI_SIZE + LUM_PHI_BLOCKS * LUM_PHI_TRACK_LENGTH * LUM_PHI_TRACK_LENGTH };

typedef union {
    struct {
        int32_t diagonal[LUM_PHI_SIZE];
        int32_t blocks[LUM_PHI_BLOCKS][LUM_PHI_TRACK_LENGTH][LUM_PHI_TRACK_LENGTH];
    };
    int32_t slots[LUM_PHI_ZERO_SLOT + 1];
} LumCompactPhi;

_Static_assert(offsetof(LumCompactPhi, blocks) == LUM_PHI_SIZE * sizeof(int32_t),
               "Phi index table assumes the blocks immediately follow the diagonal");

#include "compact_phi_offsets.h"

/* The first two blocks feed pulse-pair search directly, with the lower track as the row. */
static const int8_t lum_phi_block_index[LUM_PHI_TRACKS][LUM_PHI_TRACKS] = {
    {-1, 0, 2, 3, 4}, {0, -1, 1, 5, 6}, {2, 1, -1, 7, 8}, {3, 5, 7, -1, -1}, {4, 6, 8, -1, -1}
};

static inline int32_t lum_compact_phi_read(const LumCompactPhi *phi, int row, int column) {
    if (row == column) return phi->diagonal[row];
    const int r = row % LUM_PHI_TRACKS, c = column % LUM_PHI_TRACKS;
    const int block = lum_phi_block_index[r][c];
    if (block < 0) return 0;
    return phi->blocks[block][(r < c ? row : column) / LUM_PHI_TRACKS]
                             [(r < c ? column : row) / LUM_PHI_TRACKS];
}

static inline int32_t lum_compact_phi_read_indexed(const LumCompactPhi *phi, int row, int column) {
    return phi->slots[lum_phi_offsets[row][column]];
}

/* Each off-diagonal is a prefix correlation at a fixed lag. Store both
 * symmetric entries immediately after scaling and applying the signs. */
static inline __attribute__((always_inline)) void lum_fused_phi_build(
    const int16_t *impulse, const int *sign, unsigned scaling, int32_t phi[LUM_PHI_SIZE][LUM_PHI_SIZE],
    int32_t (*blocks)[LUM_PHI_TRACK_LENGTH][LUM_PHI_TRACK_LENGTH], int omit_tracks_34, LumCompactPhi *compact,
    const uint16_t (*offsets)[LUM_PHI_SIZE]) {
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
            /* The fixed search never queries a (3,4) pair. Its prefix still
             * contributes to later cells on the same diagonal. */
            const int r = row % LUM_PHI_TRACKS, c = column % LUM_PHI_TRACKS;
            const int block = compact && !offsets ? lum_phi_block_index[r][c] : 0;
            const int slot = offsets ? offsets[row][column] : 0;
            if (slot == LUM_PHI_ZERO_SLOT || block < 0 ||
                (omit_tracks_34 && ((residue == 1 && c == 3) || (residue == LUM_PHI_TRACKS - 1 && r == 3)))) {
                continue;
            }
            const int32_t scaled = scaling ? lum_floor_shift32(sum, scaling) : sum;
            const int32_t signed_value = lum_wrap_mac32(0, scaled, sign[row] * sign[column]);
            if (offsets) {
                compact->slots[slot] = signed_value;
                continue;
            }
            if (compact) {
                compact->blocks[block][(r < c ? row : column) / LUM_PHI_TRACKS]
                                      [(r < c ? column : row) / LUM_PHI_TRACKS] = signed_value;
                continue;
            }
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

static inline void lum_fused_phi_with_blocks(
    const int16_t *impulse, const int *sign, unsigned scaling, int32_t phi[LUM_PHI_SIZE][LUM_PHI_SIZE],
    int32_t (*blocks)[LUM_PHI_TRACK_LENGTH][LUM_PHI_TRACK_LENGTH]) {
    lum_fused_phi_build(impulse, sign, scaling, phi, blocks, 0, 0, 0);
}

static inline void lum_fused_phi_diagonals(const int16_t *impulse, const int *sign,
                                          unsigned scaling, int32_t phi[LUM_PHI_SIZE][LUM_PHI_SIZE]) {
    lum_fused_phi_build(impulse, sign, scaling, phi, 0, 0, 0, 0);
}

static inline void lum_fused_phi_sparse(const int16_t *impulse, const int *sign,
                                       unsigned scaling, int32_t phi[LUM_PHI_SIZE][LUM_PHI_SIZE]) {
    lum_fused_phi_build(impulse, sign, scaling, phi, 0, 1, 0, 0);
}

static inline void lum_fused_phi_compact(const int16_t *impulse, const int *sign,
                                        unsigned scaling, LumCompactPhi *phi) {
    lum_fused_phi_build(impulse, sign, scaling, 0, 0, 0, phi, 0);
}

static inline void lum_fused_phi_indexed(const int16_t *impulse, const int *sign,
                                        unsigned scaling, LumCompactPhi *phi) {
    phi->slots[LUM_PHI_ZERO_SLOT] = 0;
    lum_fused_phi_build(impulse, sign, scaling, 0, 0, 0, phi, lum_phi_offsets);
}
