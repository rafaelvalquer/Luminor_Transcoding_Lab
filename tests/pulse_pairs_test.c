#include "pulse_pairs_avx2.h"
#include "fixed_target_avx2.h"

#include <stdio.h>

static uint32_t next_random(uint32_t *state)
{
    *state ^= *state << 13;
    *state ^= *state >> 17;
    *state ^= *state << 5;
    return *state;
}

static int32_t signed_bits(uint32_t bits)
{
    return (int32_t)(bits <= INT32_MAX ? (int64_t)bits : (int64_t)bits - 4294967296LL);
}

static LumPulseWinner reference(const int16_t row_corr[8], const int16_t col_corr[8],
                                const int32_t row_energy[8], const int32_t col_energy[8],
                                const int32_t phi[40][40], int track, LumPulseWinner best)
{
    for (int i = 0; i < 8; ++i) {
        const int row = track + 5 * i;
        for (int j = 0; j < 8; ++j) {
            const int col = track + 1 + 5 * j;
            const uint16_t bits = (uint16_t)((int32_t)row_corr[i] + col_corr[j]);
            const int32_t corr = bits <= INT16_MAX ? bits : (int32_t)bits - 65536;
            const int32_t square = corr * corr;
            const int32_t energy = signed_bits((uint32_t)phi[row][col] + (uint32_t)row_energy[i] + (uint32_t)col_energy[j]);
            if ((int64_t)best.energy * square > (int64_t)energy * best.square) {
                best = (LumPulseWinner){square, energy, row, col};
            }
        }
    }
    return best;
}

int main(void)
{
    if (!__builtin_cpu_supports("avx2")) {
        puts("SKIP AVX2 unavailable");
        return 0;
    }
    uint32_t random = 174, target_random = 287;
    for (int trial = 0; trial < 4096; ++trial) {
        int16_t target[LUM_FIXED_SIZE], impulse[LUM_FIXED_SIZE];
        int32_t correlations[LUM_FIXED_SIZE];
        for (int i = 0; i < LUM_FIXED_SIZE; ++i) {
            target[i] = trial == 0 ? INT16_MIN : (int16_t)((int32_t)(next_random(&target_random) >> 16) - 32768);
            impulse[i] = trial == 0 ? INT16_MIN : (int16_t)((int32_t)(next_random(&target_random) >> 16) - 32768);
        }
        lum_fixed_target_avx2(target, impulse, correlations);
        for (int lag = 0; lag < LUM_FIXED_SIZE; ++lag) {
            uint32_t expected = 0;
            for (int i = lag; i < LUM_FIXED_SIZE; ++i) {
                expected += (uint32_t)((int32_t)target[i] * impulse[i - lag]);
            }
            if ((uint32_t)correlations[lag] != expected) {
                fprintf(stderr, "Fixed target correlation mismatch in trial %d, lag %d\n", trial, lag);
                return 1;
            }
        }
        int32_t phi[40][40];
        int32_t blocks[2][8][8];
        int16_t row_corr[8], col_corr[8];
        int32_t row_energy[8], col_energy[8];
        for (int i = 0; i < 40; ++i) {
            for (int j = 0; j < 40; ++j) {
                phi[i][j] = trial < 4 ? 0 : signed_bits(next_random(&random));
                if (trial % 2 == 0) phi[i][j] = (int32_t)((uint32_t)phi[i][j] & 4095);
            }
        }
        lum_pack_pulse_tracks(phi, blocks);
        for (int lane = 0; lane < 8; ++lane) {
            row_corr[lane] = trial < 4 ? 0 : (int16_t)((int32_t)(next_random(&random) >> 16) - 32768);
            col_corr[lane] = trial < 4 ? 0 : (int16_t)((int32_t)(next_random(&random) >> 16) - 32768);
            row_energy[lane] = trial < 4 ? trial - 1 : signed_bits(next_random(&random));
            col_energy[lane] = trial < 4 ? 0 : signed_bits(next_random(&random));
            if (trial % 2 == 0 && trial >= 4) {
                row_energy[lane] = 1 + (int32_t)((uint32_t)row_energy[lane] & 4095);
                col_energy[lane] = 1 + (int32_t)((uint32_t)col_energy[lane] & 4095);
            }
        }
        for (int track = 0; track < 2; ++track) {
            const LumPulseWinner start = {-1, 1, 39, 39};
            const LumPulseWinner expected = reference(row_corr, col_corr, row_energy, col_energy, phi, track, start);
            for (int use_first = 0; use_first < 2; ++use_first) {
                const LumPulseWinner actual = lum_pulse_pairs_avx2(row_corr, col_corr, row_energy, col_energy,
                                                                  blocks[track], track, track + 1, start, use_first);
                if (actual.square != expected.square || actual.energy != expected.energy ||
                    actual.row != expected.row || actual.column != expected.column) {
                    fprintf(stderr, "Pair search mismatch in trial %d, track %d, first %d\n", trial, track, use_first);
                    return 1;
                }
            }
        }
    }
    puts("PASS AVX2: 163840 target correlations and 8192 two-track searches per variant");
    return 0;
}
