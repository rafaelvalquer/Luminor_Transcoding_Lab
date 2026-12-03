#include "fused_phi.h"

#include <stdio.h>
#include <string.h>

static int32_t expected(const int16_t *impulse, const int *sign, int row, int column, unsigned scale) {
    if (row == column) return row + 1;
    if (row < column) {
        const int swap = row;
        row = column;
        column = swap;
    }
    const int lag = row - column;
    if (lag % LUM_PHI_TRACKS == 0) return 0;
    int64_t sum = 0;
    for (int k = 0; k < LUM_PHI_SIZE - row; ++k)
        sum += (int32_t)impulse[k] * impulse[k + lag];
    const int64_t modulus = INT64_C(4294967296);
    sum %= modulus;
    if (sum > INT32_MAX) sum -= modulus;
    if (sum < INT32_MIN) sum += modulus;
    const int64_t divisor = INT64_C(1) << scale;
    sum = (sum < 0 ? sum - (divisor - 1) : sum) / divisor;
    sum *= sign[row] * sign[column];
    if (sum > INT32_MAX) sum -= modulus;
    return (int32_t)sum;
}

int main(void) {
    uint32_t random = 173;
    for (int sample = 0; sample < 256; ++sample) {
        int16_t impulse[LUM_PHI_SIZE];
        int sign[LUM_PHI_SIZE];
        for (int k = 0; k < LUM_PHI_SIZE; ++k) {
            random = random * UINT32_C(1664525) + UINT32_C(1013904223);
            impulse[k] = sample ? (int16_t)((int32_t)(random >> 16) - 32768) : INT16_MIN;
            sign[k] = (random & UINT32_C(0x4000)) ? 1 : -1;
        }
        for (unsigned scale = 0; scale <= 4; ++scale) {
            int32_t phi[LUM_PHI_SIZE][LUM_PHI_SIZE] = {{0}};
            int32_t with_blocks[LUM_PHI_SIZE][LUM_PHI_SIZE] = {{0}};
            int32_t sparse[LUM_PHI_SIZE][LUM_PHI_SIZE] = {{0}};
            LumCompactPhi compact;
            LumCompactPhi indexed;
            int32_t blocks[2][LUM_PHI_TRACK_LENGTH][LUM_PHI_TRACK_LENGTH];
            for (int k = 0; k < LUM_PHI_SIZE; ++k) {
                phi[k][k] = with_blocks[k][k] = sparse[k][k] = compact.diagonal[k] = indexed.diagonal[k] = k + 1;
            }
            for (int t = 0; t < 2; ++t)
                for (int r = 0; r < LUM_PHI_TRACK_LENGTH; ++r)
                    for (int c = 0; c < LUM_PHI_TRACK_LENGTH; ++c) blocks[t][r][c] = INT32_MAX;
            for (int t = 0; t < LUM_PHI_BLOCKS; ++t)
                for (int r = 0; r < LUM_PHI_TRACK_LENGTH; ++r)
                    for (int c = 0; c < LUM_PHI_TRACK_LENGTH; ++c)
                        compact.blocks[t][r][c] = indexed.blocks[t][r][c] = INT32_MAX;
            indexed.slots[LUM_PHI_ZERO_SLOT] = INT32_MAX;
            lum_fused_phi_diagonals(impulse, sign, scale, phi);
            lum_fused_phi_with_blocks(impulse, sign, scale, with_blocks, blocks);
            lum_fused_phi_sparse(impulse, sign, scale, sparse);
            lum_fused_phi_compact(impulse, sign, scale, &compact);
            lum_fused_phi_indexed(impulse, sign, scale, &indexed);
            if (memcmp(phi, with_blocks, sizeof(phi))) {
                fprintf(stderr, "Direct block generation changed Phi at vector %d, scale %u\n", sample, scale);
                return 1;
            }
            for (int t = 0; t < 2; ++t)
                for (int r = 0; r < LUM_PHI_TRACK_LENGTH; ++r)
                    for (int c = 0; c < LUM_PHI_TRACK_LENGTH; ++c)
                        if (blocks[t][r][c] != phi[t + 5*r][t + 1 + 5*c] ||
                            compact.blocks[t][r][c] != phi[t + 5*r][t + 1 + 5*c] ||
                            indexed.blocks[t][r][c] != phi[t + 5*r][t + 1 + 5*c]) {
                            fprintf(stderr, "Block %d differs at vector %d, scale %u, entry (%d,%d)\n",
                                    t, sample, scale, r, c);
                            return 1;
                        }
            for (int row = 0; row < LUM_PHI_SIZE; ++row) {
                for (int col = 0; col < LUM_PHI_SIZE; ++col) {
                    const int r = row % LUM_PHI_TRACKS, c = col % LUM_PHI_TRACKS;
                    const int omitted = (r == 3 && c == 4) || (r == 4 && c == 3);
                    if (sparse[row][col] != (omitted ? 0 : phi[row][col]) ||
                        lum_compact_phi_read(&compact, row, col) != sparse[row][col] ||
                        lum_compact_phi_read_indexed(&indexed, row, col) != sparse[row][col]) {
                        fprintf(stderr, "Sparse, compact or indexed Phi differs at vector %d, scale %u, entry (%d,%d)\n",
                                sample, scale, row, col);
                        return 1;
                    }
                    if (phi[row][col] != expected(impulse, sign, row, col, scale)) {
                        fprintf(stderr, "Phi differs at vector %d, scale %u, entry (%d,%d)\n", sample, scale, row, col);
                        return 1;
                    }
                }
            }
        }
    }
    puts("PASS fused, direct, sparse, compact and indexed Phi against fixed-width correlation");
    return 0;
}
