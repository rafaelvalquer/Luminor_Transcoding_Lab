#include "fixed_g1_rcm.h"

#include <stdio.h>
#include <string.h>

static int32_t ref_signed(int64_t value, unsigned width) {
    const int64_t size = INT64_C(1) << width;
    const int64_t midpoint = size / 2;
    value %= size;
    if (value >= midpoint) value -= size;
    if (value < -midpoint) value += size;
    return (int32_t)value;
}

static int32_t square_at(const int16_t corr[40], int position) {
    const int32_t value = corr[position];
    return value * value;
}

/* Independent reference. Find each rank by repeated full-track scans,
 * then form the energy from all ten matrix entries at every leaf. */
static bool reference(const int16_t corr[40], const int32_t phi[40][40], int chosen[4], int keep) {
    int top[4][5];
    int pivot = 0;
    for (int i = 0; i < 40; ++i) {
        if (phi[i][i] <= 0) return false;
        if ((int64_t)square_at(corr, i) * phi[pivot][pivot] >
            (int64_t)square_at(corr, pivot) * phi[i][i]) {
            pivot = i;
        }
    }
    const int pivot_track = pivot % 5 < 3 ? pivot % 5 : 3;
    int count[4];
    for (int track = 0; track < 4; ++track) {
        count[track] = track == pivot_track ? 1 : keep;
        if (track == pivot_track) {
            top[track][0] = pivot;
            continue;
        }
        bool used[40] = {false};
        for (int rank = 0; rank < keep; ++rank) {
            int position = -1;
            for (int i = 0; i < 40; ++i) {
                const int physical = i % 5;
                if (used[i] || (physical < 3 ? physical : 3) != track) continue;
                if (position < 0 || (int64_t)square_at(corr, i) * phi[position][position] >
                    (int64_t)square_at(corr, position) * phi[i][i]) {
                    position = i;
                }
            }
            used[position] = true;
            top[track][rank] = position;
        }
    }
    int32_t best_square = -1, best_energy = 1;
    int winner[4] = {0};
    for (int a = 0; a < count[0]; ++a)
        for (int b = 0; b < count[1]; ++b)
            for (int c = 0; c < count[2]; ++c)
                for (int d = 0; d < count[3]; ++d) {
                    const int p[4] = {top[0][a], top[1][b], top[2][c], top[3][d]};
                    int64_t sum = 0, total = 0;
                    for (int i = 0; i < 4; ++i) {
                        sum += corr[p[i]];
                        for (int j = 0; j <= i; ++j) total += phi[p[i]][p[j]];
                    }
                    const int32_t energy = ref_signed(total, 32);
                    if (energy <= 0) return false;
                    const int32_t correlation = ref_signed(sum, 16);
                    const int32_t square = correlation * correlation;
                    if ((int64_t)square * best_energy > (int64_t)best_square * energy) {
                        best_square = square;
                        best_energy = energy;
                        memcpy(winner, p, sizeof(winner));
                    }
                }
    memcpy(chosen, winner, sizeof(winner));
    return true;
}

static int check(const int16_t corr[40], const int32_t phi[40][40]) {
    for (int keep = LUM_RCM_MIN_KEEP; keep <= LUM_RCM_MAX_KEEP; ++keep) {
        int expected[4] = {-1, -1, -1, -1};
        int actual[4] = {-1, -1, -1, -1};
        if (reference(corr, phi, expected, keep) != lum_fixed_g1_rcm(corr, phi, actual, keep) ||
            memcmp(expected, actual, sizeof(expected))) {
            fprintf(stderr, "Fixed-G1-RCM N=%d differs from the independently ranked search\n", keep);
            return 0;
        }
    }
    return 1;
}

static uint32_t next_random(uint32_t *state) {
    *state = *state * UINT32_C(1664525) + UINT32_C(1013904223);
    return *state;
}

int main(void) {
    _Static_assert(LUM_RCM_DEFAULT_KEEP == 4, "The existing Fixed-G1-RCM family must keep its width");
    _Static_assert(LUM_RCM_MAX_KEEP == 5, "The independent oracle covers widths through N=5");
    int16_t corr[40] = {0};
    int32_t phi[40][40] = {{0}};
    for (int i = 0; i < 40; ++i) phi[i][i] = 1;
    /* All scores tie. Indices 3 and 4 belong to the same logical track. */
    const int earliest[4] = {0, 1, 2, 3};
    int chosen[4];
    for (int keep = LUM_RCM_MIN_KEEP; keep <= LUM_RCM_MAX_KEEP; ++keep) {
        if (!lum_fixed_g1_rcm(corr, phi, chosen, keep) || memcmp(chosen, earliest, sizeof(earliest))) return 1;
    }

    corr[0] = 10;
    phi[0][0] = 100;
    corr[5] = 9;
    for (int keep = LUM_RCM_MIN_KEEP; keep <= LUM_RCM_MAX_KEEP; ++keep) {
        if (!lum_fixed_g1_rcm(corr, phi, chosen, keep) || chosen[0] != 5) return 1;
    }
    corr[39] = INT16_MAX;
    for (int keep = LUM_RCM_MIN_KEEP; keep <= LUM_RCM_MAX_KEEP; ++keep) {
        if (!lum_fixed_g1_rcm(corr, phi, chosen, keep) || chosen[3] != 39) return 1;
    }
    if (!check(corr, phi)) return 1;

    phi[0][0] = 0;
    if (!check(corr, phi)) return 1;
    phi[0][0] = -1;
    if (!check(corr, phi)) return 1;
    /* Four positive diagonals wrap to -4. Cross terms can make the result
     * positive again, so check both domains without signed overflow. */
    for (int i = 0; i < 40; ++i) phi[i][i] = INT32_MAX;
    if (!check(corr, phi)) return 1;
    for (int i = 0; i < 40; ++i)
        for (int j = 0; j < i; ++j) phi[i][j] = phi[j][i] = 1;
    if (!check(corr, phi)) return 1;

    memset(corr, 0, sizeof(corr));
    memset(phi, 0, sizeof(phi));
    for (int i = 0; i < 40; ++i) phi[i][i] = 100;
    corr[0] = 100;
    for (int rank = 0; rank < 5; ++rank) {
        const int position = 1 + 5 * rank;
        corr[position] = (int16_t)(90 - rank);
        phi[0][position] = phi[position][0] = -10 * rank;
    }
    /* Lower-ranked singletons become better full candidates as N grows. */
    for (int keep = LUM_RCM_MIN_KEEP; keep <= LUM_RCM_MAX_KEEP; ++keep) {
        if (!lum_fixed_g1_rcm(corr, phi, chosen, keep) || chosen[1] != 1 + 5 * (keep - 1)) return 1;
    }
    if (!check(corr, phi)) return 1;

    /* Only N=5 visits this zero-energy fifth-ranked position. */
    phi[0][21] = phi[21][0] = -400;
    if (!check(corr, phi)) return 1;
    if (!lum_fixed_g1_rcm(corr, phi, chosen, 4) || chosen[1] != 16) return 1;
    const int fourth[4] = {chosen[0], chosen[1], chosen[2], chosen[3]};
    if (lum_fixed_g1_rcm(corr, phi, chosen, 5) || memcmp(chosen, fourth, sizeof(chosen))) return 1;

    /* N=4 also falls back when its deepest rank has zero energy. */
    phi[0][16] = phi[16][0] = -400;
    if (!check(corr, phi)) return 1;
    if (!lum_fixed_g1_rcm(corr, phi, chosen, 3)) return 1;
    const int before_fallback[4] = {chosen[0], chosen[1], chosen[2], chosen[3]};
    if (lum_fixed_g1_rcm(corr, phi, chosen, 4) || memcmp(chosen, before_fallback, sizeof(chosen))) return 1;
    if (lum_fixed_g1_rcm(corr, phi, chosen, 1) || lum_fixed_g1_rcm(corr, phi, chosen, 6) ||
        memcmp(chosen, before_fallback, sizeof(chosen))) return 1;

    uint32_t random = 722;
    for (int trial = 0; trial < 4096; ++trial) {
        for (int i = 0; i < 40; ++i) {
            corr[i] = (int16_t)((int32_t)(next_random(&random) >> 16) - 32768);
            phi[i][i] = 400 + (int32_t)(next_random(&random) >> 24);
            for (int j = 0; j < i; ++j) {
                const int32_t cross = (int32_t)(next_random(&random) >> 25) - 64;
                phi[i][j] = phi[j][i] = cross;
            }
        }
        if (!check(corr, phi)) {
            fprintf(stderr, "Fixed-G1-RCM mismatch on case %d\n", trial);
            return 1;
        }
    }
    puts("PASS Fixed-G1-RCM N=2/3/4/5 against independent search on 4096 subframes per width and boundary cases");
    return 0;
}
