#include "fused_phi.h"

#include <stdio.h>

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
            for (int k = 0; k < LUM_PHI_SIZE; ++k) phi[k][k] = k + 1;
            lum_fused_phi_diagonals(impulse, sign, scale, phi);
            for (int row = 0; row < LUM_PHI_SIZE; ++row)
                for (int col = 0; col < LUM_PHI_SIZE; ++col)
                    if (phi[row][col] != expected(impulse, sign, row, col, scale)) {
                        fprintf(stderr, "Phi differs at vector %d, scale %u, entry (%d,%d)\n", sample, scale, row, col);
                        return 1;
                    }
        }
    }
    puts("PASS fused Phi against direct fixed-width correlation");
    return 0;
}
