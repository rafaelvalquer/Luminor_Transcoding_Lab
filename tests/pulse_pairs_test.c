#include "pulse_pairs_avx2.h"
#include "pulse_gram_positive.h"
#include "pulse_pass_observation.h"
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

static int same_winner(LumPulseWinner actual, LumPulseWinner expected)
{
    return actual.square == expected.square && actual.energy == expected.energy &&
           actual.row == expected.row && actual.column == expected.column;
}

static LumPulseWinner merge_winner(LumPulseWinner global, LumPulseWinner local)
{
    return (int64_t)global.energy * local.square > (int64_t)local.energy * global.square ? local : global;
}

__attribute__((target("avx2")))
static LumPulseWinner count_pruned_rows(const int16_t row_corr[8], const int16_t col_corr[8],
                                       const int32_t row_energy[8], const int32_t col_energy[8],
                                       const int32_t block[8][8], int track, LumPulseWinner best,
                                       const LumPulseRange phi_ranges[8], unsigned *rows_pruned)
{
    return lum_pulse_pairs_search(row_corr, col_corr, row_energy, col_energy, block, track, track + 1,
                                  best, 0, phi_ranges, rows_pruned, 0, 0, 0);
}

static int check_seed_edges(void)
{
    static const struct {
        const char *name;
        int16_t first_correlation, remaining_correlation;
        int32_t last_phi;
        LumPulseWinner global;
        unsigned seeded, replays, extra_candidates;
    } cases[] = {
        {"strict tie with global", 10, 10, 0, {100, 10, 39, 39}, 1, 0, 0},
        {"earliest new winner", 10, 10, 0, {81, 10, 39, 39}, 1, 0, 0},
        {"zero incumbent energy", 10, 10, 0, {100, 0, 39, 39}, 0, 0, 0},
        {"negative incumbent energy", 10, 10, 0, {100, -10, 39, 39}, 0, 0, 0},
        {"uninitialized incumbent", 10, 10, 0, {-1, 1, 39, 39}, 0, 0, 0},
        {"negative late energy must restore local order", 0, 0, -11, {100, 10, 39, 39}, 1, 1, 0},
        {"zero energy after provisional improvement", 11, 0, -10, {100, 10, 39, 39}, 1, 1, 8},
        {"wrapped negative energy after provisional improvement", 11, 0, INT32_MAX,
            {100, 10, 39, 39}, 1, 1, 8},
    };
    const LumPulseWinner start = {-1, 1, 39, 39};
    for (unsigned test = 0; test < sizeof(cases) / sizeof(cases[0]); ++test) {
        int16_t row_corr[8], col_corr[8] = {0};
        int32_t row_energy[8], col_energy[8] = {0};
        int32_t phi[40][40] = {{0}}, blocks[2][8][8];
        for (int row = 0; row < 8; ++row) {
            row_corr[row] = row == 0 ? cases[test].first_correlation : cases[test].remaining_correlation;
            row_energy[row] = 10;
        }
        phi[35][36] = cases[test].last_phi;
        lum_pack_pulse_tracks(phi, blocks);
        const LumPulseWinner local = reference(row_corr, col_corr, row_energy, col_energy, phi, 0, start);
        const LumPulseWinner global = cases[test].global;
        LumPulseSeedCounts counts = {0}, control_counts = {0};
        const LumPulseWinner actual = lum_pulse_pairs_seeded_avx2(row_corr, col_corr, row_energy, col_energy,
                                                                 blocks[0], 0, 1, start, &global, &counts);
        const LumPulseWinner control = lum_pulse_pairs_seeded_avx2(row_corr, col_corr, row_energy, col_energy,
                                                                  blocks[0], 0, 1, start, 0, &control_counts);
        if (!same_winner(control, local) ||
            !same_winner(merge_winner(global, actual), merge_winner(global, local)) ||
            ((!cases[test].seeded || cases[test].replays) && !same_winner(actual, local)) ||
            counts.passes != 1 || counts.seeded != cases[test].seeded || counts.replays != cases[test].replays ||
            (test == 0 && counts.scalar_candidates != 0) ||
            (cases[test].replays &&
             counts.scalar_candidates != control_counts.scalar_candidates + cases[test].extra_candidates)) {
            fprintf(stderr, "Global seed differs from the sequential reference on %s\n", cases[test].name);
            return 0;
        }
    }
    return 1;
}

static int check_gram_certificate(void)
{
    static const struct {
        uint64_t total;
        int16_t first;
        unsigned scaling;
        int expected;
    } cases[] = {
        {0, 0, 0, 0},
        {16, 4, 0, 0},
        {25, 5, 0, 1},
        {25, -5, 1, 0},
        {UINT64_C(268435454), 4096, 0, 1},
        {UINT64_C(268435455), 4096, 0, 0},
        {UINT64_C(1073741824), INT16_MIN, 3, 1},
        {UINT64_C(2147483648), INT16_MIN, 3, 0},
        {UINT64_C(2093796557), INT16_MIN, 3, 1},
        {UINT64_C(2093796558), INT16_MIN, 3, 0},
        {UINT64_C(16777216), 4096, 4, 0},
    };
    for (unsigned i = 0; i < sizeof(cases) / sizeof(cases[0]); ++i) {
        if (lum_pulse_gram_energy_positive(cases[i].total, cases[i].first, cases[i].scaling) != cases[i].expected) {
            fprintf(stderr, "Gram certificate mismatch at boundary %u\n", i);
            return 0;
        }
    }

    int16_t correlations[40] = {0};
    for (int i = 2; i < 40; i += 5) correlations[i] = INT16_MIN;
    LumPulsePair track_peaks[3] = {
        lum_pulse_top_two(correlations, 2), lum_pulse_top_two(correlations, 3), lum_pulse_top_two(correlations, 4)
    };
    if (lum_pulse_gram_tracks_ready(track_peaks)) return 0;
    correlations[2] = INT16_MAX;
    track_peaks[0] = lum_pulse_top_two(correlations, 2);
    if (lum_pulse_gram_tracks_ready(track_peaks)) return 0;
    correlations[7] = INT16_MAX;
    track_peaks[0] = lum_pulse_top_two(correlations, 2);
    return lum_pulse_gram_tracks_ready(track_peaks) &&
           track_peaks[0].candidates[0].index == 2 && track_peaks[0].candidates[1].index == 7;
}

static int check_pass_bound(void)
{
    int16_t corr[40] = {0};
    int32_t maxima[3] = {0};
    corr[35] = 8192;
    corr[1] = 7;
    corr[17] = 37;
    if (!lum_pulse_pass_maxima(corr, maxima) || maxima[0] != 8192 || maxima[1] != 7 || maxima[2] != 37) return 0;
    corr[39] = 8193;
    if (lum_pulse_pass_maxima(corr, maxima)) return 0;
    corr[39] = INT16_MIN;
    if (lum_pulse_pass_maxima(corr, maxima)) return 0;

    return lum_pulse_pass_cannot_win(100, 3, 4, 3, 81, 81) &&
           !lum_pulse_pass_cannot_win(100, 3, 4, 3, 80, 81) &&
           lum_pulse_pass_cannot_win(INT32_MAX, 16384, 8192, 8192, INT32_C(1073741824), INT32_MAX) &&
           !lum_pulse_pass_cannot_win(INT32_MAX, 16384, 8192, 8192, INT32_C(1073741823), INT32_MAX);
}

static int check_bound_edges(void)
{
    static const struct {
        const char *name;
        int16_t row_corr, col_corr;
        int32_t row_energy, col_energy, phi, first_phi;
        LumPulseWinner start;
        unsigned pruned;
    } cases[] = {
        {"exact tie", 8, 2, 6, 2, 2, 2, {100, 10, 39, 39}, 8},
        {"positive energy limit", 8, 2, -INT32_MAX, INT32_MAX, INT32_MAX, INT32_MAX,
            {100, INT32_MAX, 39, 39}, 8},
        {"zero energy", 8, 2, 0, 0, 0, 0, {100, 10, 39, 39}, 0},
        {"negative energy", 8, 2, 0, -1, 0, 0, {100, 10, 39, 39}, 0},
        {"mixed energy", 8, 2, 1, 0, 0, -2, {100, 10, 39, 39}, 0},
        {"nonpositive incumbent", 8, 2, 0, 0, 0, 0, {100, 0, 39, 39}, 0},
        {"positive signed overflow", 8, 2, INT32_MAX, 1, 0, 0, {100, 10, 39, 39}, 0},
        {"negative signed overflow", 8, 2, INT32_MIN, INT32_MIN, 1, 1, {100, 1, 39, 39}, 0},
        {"correlation wrap tie", INT16_MAX, 1, 10, 0, 0, 0, {1073741824, 10, 39, 39}, 8},
        {"correlation wrap winner", INT16_MAX, 1, 10, 0, 0, 0, {100, 10, 39, 39}, 7},
        {"correlation wrap conservative", INT16_MIN, -1, 10, 0, 0, 0, {100, 10, 39, 39}, 0},
    };
    for (unsigned test = 0; test < sizeof(cases) / sizeof(cases[0]); ++test) {
        int32_t phi[40][40] = {{0}};
        int32_t blocks[2][8][8], row_energy[8], col_energy[8];
        int16_t row_corr[8], col_corr[8];
        LumPulseRange phi_ranges[2][8];
        int positive = cases[test].start.energy > 0;
        for (int i = 0; i < 8; ++i) {
            row_corr[i] = cases[test].row_corr;
            col_corr[i] = cases[test].col_corr;
            row_energy[i] = cases[test].row_energy;
            col_energy[i] = cases[test].col_energy;
            for (int j = 0; j < 8; ++j) {
                phi[5 * i][1 + 5 * j] = j == 0 ? cases[test].first_phi : cases[test].phi;
                const int32_t energy = signed_bits((uint32_t)row_energy[i] + (uint32_t)cases[test].col_energy +
                                                   (uint32_t)phi[5 * i][1 + 5 * j]);
                positive &= energy > 0;
            }
        }
        lum_pack_pulse_tracks_with_ranges(phi, blocks, phi_ranges);
        const LumPulseWinner start = cases[test].start;
        const LumPulseWinner expected = reference(row_corr, col_corr, row_energy, col_energy, phi, 0, start);
        unsigned pruned = 0;
        const LumPulseWinner actual = count_pruned_rows(row_corr, col_corr, row_energy, col_energy, blocks[0],
                                                       0, start, phi_ranges[0], &pruned);
        const LumPulseWinner timed = lum_pulse_pairs_bounded_avx2(row_corr, col_corr, row_energy, col_energy,
                                                                  blocks[0], 0, 1, start, phi_ranges[0]);
        const LumPulseWinner gram = lum_pulse_pairs_gram_avx2(row_corr, col_corr, row_energy, col_energy,
                                                             blocks[0], 0, 1, start, positive);
        if (!same_winner(gram, expected)) {
            fprintf(stderr, "Gram-positive pair search mismatch on %s\n", cases[test].name);
            return 0;
        }
        if (!same_winner(actual, expected) || !same_winner(timed, expected) || pruned != cases[test].pruned) {
            fprintf(stderr, "Bound mismatch on %s: pruned %u, expected %u\n", cases[test].name, pruned,
                    cases[test].pruned);
            return 0;
        }
    }
    return 1;
}

int main(void)
{
    if (!__builtin_cpu_supports("avx2")) {
        puts("SKIP AVX2 unavailable");
        return 0;
    }
    if (!check_seed_edges() || !check_gram_certificate() || !check_pass_bound() || !check_bound_edges()) return 1;
    unsigned rows_pruned = 0;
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
        LumPulseRange phi_ranges[2][8];
        int16_t row_corr[8], col_corr[8];
        int32_t row_energy[8], col_energy[8];
        for (int i = 0; i < 40; ++i) {
            for (int j = 0; j < 40; ++j) {
                phi[i][j] = trial < 4 ? 0 : signed_bits(next_random(&random));
                if (trial % 2 == 0) phi[i][j] = (int32_t)((uint32_t)phi[i][j] & 4095);
            }
        }
        lum_pack_pulse_tracks_with_ranges(phi, blocks, phi_ranges);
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
                if (!same_winner(actual, expected)) {
                    fprintf(stderr, "Pair search mismatch in trial %d, track %d, first %d\n", trial, track, use_first);
                    return 1;
                }
            }
            const LumPulseWinner bounded = count_pruned_rows(row_corr, col_corr, row_energy, col_energy,
                                                             blocks[track], track, start, phi_ranges[track],
                                                             &rows_pruned);
            if (!same_winner(bounded, expected)) {
                fprintf(stderr, "Bounded pair search mismatch in trial %d, track %d\n", trial, track);
                return 1;
            }
            const int positive = trial % 2 == 0 && trial >= 4;
            const LumPulseWinner gram = lum_pulse_pairs_gram_avx2(row_corr, col_corr, row_energy, col_energy,
                                                                  blocks[track], track, track + 1, start, positive);
            if (!same_winner(gram, expected)) {
                fprintf(stderr, "Gram-positive pair search mismatch in trial %d, track %d\n", trial, track);
                return 1;
            }
            const LumPulseWinner global = {INT32_C(1000003) * (trial % 997), trial % 101 - 10, 39, 39};
            const LumPulseWinner seeded = lum_pulse_pairs_seeded_avx2(row_corr, col_corr, row_energy, col_energy,
                                                                    blocks[track], track, track + 1, start, &global, 0);
            if (!same_winner(merge_winner(global, seeded), merge_winner(global, expected))) {
                fprintf(stderr, "Global-seeded pair search mismatch in trial %d, track %d\n", trial, track);
                return 1;
            }
        }
    }
    puts("PASS AVX2: 163840 target correlations and 8192 two-track searches per variant");
    printf("Exact row pruning on synthetic cases: %u / %u rows (%u candidates skipped)\n",
           rows_pruned, 4096u * 2 * 8, rows_pruned * 8);
    return 0;
}
