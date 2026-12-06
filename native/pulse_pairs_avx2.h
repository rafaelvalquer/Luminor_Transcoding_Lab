#ifndef LUMINOR_PULSE_PAIRS_AVX2_H
#define LUMINOR_PULSE_PAIRS_AVX2_H

#include <immintrin.h>
#include <stdint.h>

typedef struct {
    int32_t square, energy;
    int row, column;
} LumPulseWinner;

typedef struct {
    uint64_t passes, seeded, replays, scalar_candidates;
} LumPulseSeedCounts;

typedef struct {
    int32_t low, high;
} LumPulseRange;

#ifndef LUM_PULSE_FIRST
#define LUM_PULSE_FIRST 0
#endif

static inline void lum_pulse_range_include(LumPulseRange *range, int32_t value)
{
    range->low = value < range->low ? value : range->low;
    range->high = value > range->high ? value : range->high;
}

/* Four-pulse search uses two fixed pairs of tracks (0,1) and (1,2), each
 * revisited after switching the fourth track. Pack their 8x8 blocks once. */
__attribute__((always_inline))
static inline void lum_pack_pulse_tracks_with_ranges(const int32_t phi[40][40], int32_t blocks[2][8][8],
                                                     LumPulseRange ranges[2][8])
{
    for (int track = 0; track < 2; ++track) {
        for (int i = 0; i < 8; ++i) {
            LumPulseRange row = {INT32_MAX, INT32_MIN};
            for (int j = 0; j < 8; ++j) {
                const int32_t value = phi[track + 5 * i][track + 1 + 5 * j];
                blocks[track][i][j] = value;
                if (ranges) lum_pulse_range_include(&row, value);
            }
            if (ranges) ranges[track][i] = row;
        }
    }
}

static inline void lum_pack_pulse_tracks(const int32_t phi[40][40], int32_t blocks[2][8][8])
{
    lum_pack_pulse_tracks_with_ranges(phi, blocks, 0);
}

/* Certify that each final modular energy equals a positive, representable
 * signed sum. Intermediate wrap in an addition does not affect that result. */
static inline int lum_pulse_row_prunable(int16_t row_corr, int32_t row_energy, LumPulseRange col_corr,
                                         LumPulseRange col_energy, LumPulseRange phi, LumPulseWinner best)
{
    if (best.energy <= 0 || best.square < 0) return 0;
    const int64_t low = (int64_t)row_energy + col_energy.low + phi.low;
    const int64_t high = (int64_t)row_energy + col_energy.high + phi.high;
    if (low < 1 || high > INT32_MAX) return 0;

    const int32_t corr_low = (int32_t)row_corr + col_corr.low;
    const int32_t corr_high = (int32_t)row_corr + col_corr.high;
    int32_t upper_square = INT32_C(1073741824);
    if (corr_low >= INT16_MIN && corr_high <= INT16_MAX) {
        const int32_t max_magnitude = corr_high > -corr_low ? corr_high : -corr_low;
        upper_square = max_magnitude * max_magnitude;
    }
    /* Equality loses the original strict comparison, so a tie can be pruned. */
    return (int64_t)upper_square * best.energy <= low * best.square;
}

/* With positive denominators, failing to beat the incumbent proves a pair
 * cannot beat any later winner. With nonpositive energies, keep the upstream
 * sequential comparisons even when that ratio interpretation is invalid. */
__attribute__((target("avx2"), always_inline))
static inline LumPulseWinner lum_pulse_pairs_search(const int16_t row_corr[8], const int16_t col_corr[8],
                                                   const int32_t row_energy[8], const int32_t col_energy[8],
                                                   const int32_t block[8][8], int row_start, int col_start,
                                                   LumPulseWinner best, int use_first_contender,
                                                   const LumPulseRange phi_ranges[8], unsigned *rows_pruned,
                                                   int positive_energies, const LumPulseWinner *seed,
                                                   LumPulseSeedCounts *seed_counts)
{
    const LumPulseWinner unseeded = best;
    int seeded = seed && seed->energy > 0 && seed->square >= 0;
    if (seeded) best = *seed;
    if (seed_counts) {
        ++seed_counts->passes;
        seed_counts->seeded += seeded;
    }
    LumPulseRange corr_range = {INT32_MAX, INT32_MIN};
    LumPulseRange energy_range = {INT32_MAX, INT32_MIN};
    if (phi_ranges) {
        for (int column = 0; column < 8; ++column) {
            lum_pulse_range_include(&corr_range, col_corr[column]);
            lum_pulse_range_include(&energy_range, col_energy[column]);
        }
    }

    const __m128i col = _mm_loadu_si128((const __m128i *)col_corr);
    const __m256i col_base = _mm256_loadu_si256((const __m256i *)col_energy);
    const __m256i zero = _mm256_setzero_si256();
    for (int row = 0; row < 8; ++row) {
        if (phi_ranges && lum_pulse_row_prunable(row_corr[row], row_energy[row], corr_range, energy_range,
                                                 phi_ranges[row], best)) {
            if (rows_pruned) ++*rows_pruned;
            continue;
        }
        const __m128i corr = _mm_add_epi16(_mm_set1_epi16(row_corr[row]), col);
        const __m256i wide_corr = _mm256_cvtepi16_epi32(corr);
        const __m256i squares = _mm256_mullo_epi32(wide_corr, wide_corr);
        const __m256i energy = _mm256_add_epi32(_mm256_set1_epi32(row_energy[row]),
            _mm256_add_epi32(col_base, _mm256_loadu_si256((const __m256i *)block[row])));

        unsigned contenders = 0xff;
        const int filtered = positive_energies ||
            (best.energy > 0 && _mm256_movemask_epi8(_mm256_cmpgt_epi32(energy, zero)) == -1);
        if (filtered) {
            const __m256i previous_energy = _mm256_set1_epi32(best.energy);
            const __m256i previous_square = _mm256_set1_epi32(best.square);
            const __m256i even = _mm256_cmpgt_epi64(_mm256_mul_epi32(squares, previous_energy),
                                                   _mm256_mul_epi32(energy, previous_square));
            const __m256i odd = _mm256_cmpgt_epi64(_mm256_mul_epi32(_mm256_srli_epi64(squares, 32), previous_energy),
                                                  _mm256_mul_epi32(_mm256_srli_epi64(energy, 32), previous_square));
            // The low and high dwords of each comparison correspond to a pair of candidates.
            const __m256i comparisons = _mm256_blend_epi32(even, odd, 0xaa);
            contenders = (unsigned)_mm256_movemask_ps(_mm256_castsi256_ps(comparisons));
            if (!contenders) continue;
        } else if (seeded) {
            /* A nonpositive denominator invalidates the ratio order. Replay
             * all rows in the original order with the original incumbent. */
            best = unseeded;
            seeded = 0;
            if (seed_counts) ++seed_counts->replays;
            row = -1;
            continue;
        }

        if (use_first_contender && filtered) {
            /* The mask already proves the first surviving lane beats the unchanged incumbent. */
            const int column = __builtin_ctz(contenders);
            const __m256i index = _mm256_set1_epi32(column);
            best = (LumPulseWinner){
                _mm256_cvtsi256_si32(_mm256_permutevar8x32_epi32(squares, index)),
                _mm256_cvtsi256_si32(_mm256_permutevar8x32_epi32(energy, index)),
                row_start + 5 * row, col_start + 5 * column
            };
            contenders &= contenders - 1;
            if (!contenders) continue;
        }

        int32_t square_values[8], energy_values[8];
        _mm256_storeu_si256((__m256i *)square_values, squares);
        _mm256_storeu_si256((__m256i *)energy_values, energy);
        if (seed_counts) seed_counts->scalar_candidates += __builtin_popcount(contenders);
        while (contenders) {
            const int column = __builtin_ctz(contenders);
            contenders &= contenders - 1;
            if ((int64_t)best.energy * square_values[column] > (int64_t)energy_values[column] * best.square) {
                best.square = square_values[column];
                best.energy = energy_values[column];
                best.row = row_start + 5 * row;
                best.column = col_start + 5 * column;
            }
        }
    }
    return best;
}

__attribute__((target("avx2")))
static inline LumPulseWinner lum_pulse_pairs_avx2(const int16_t row_corr[8], const int16_t col_corr[8],
                                                 const int32_t row_energy[8], const int32_t col_energy[8],
                                                 const int32_t block[8][8], int row_start, int col_start,
                                                 LumPulseWinner best, int use_first_contender)
{
    return lum_pulse_pairs_search(row_corr, col_corr, row_energy, col_energy, block, row_start, col_start,
                                  best, use_first_contender, 0, 0, 0, 0, 0);
}

/* A seed represents the already selected global winner. The caller must
 * merge the returned value into that same winner with a strict comparison. */
__attribute__((target("avx2")))
static inline LumPulseWinner lum_pulse_pairs_seeded_avx2(const int16_t row_corr[8], const int16_t col_corr[8],
    const int32_t row_energy[8], const int32_t col_energy[8], const int32_t block[8][8],
    int row_start, int col_start, LumPulseWinner best, const LumPulseWinner *seed, LumPulseSeedCounts *counts)
{
    return lum_pulse_pairs_search(row_corr, col_corr, row_energy, col_energy, block, row_start, col_start,
                                  best, 0, 0, 0, 0, seed, counts);
}

/* The caller certifies every candidate and incumbent energy before entering
 * this variant. Pass a constant so no per-row certificate branch remains. */
__attribute__((target("avx2")))
static inline LumPulseWinner lum_pulse_pairs_gram_avx2(const int16_t row_corr[8], const int16_t col_corr[8],
    const int32_t row_energy[8], const int32_t col_energy[8], const int32_t block[8][8],
    int row_start, int col_start, LumPulseWinner best, int positive_energies)
{
    if (positive_energies) {
        return lum_pulse_pairs_search(row_corr, col_corr, row_energy, col_energy, block, row_start, col_start,
                                      best, 0, 0, 0, 1, 0, 0);
    }
    return lum_pulse_pairs_avx2(row_corr, col_corr, row_energy, col_energy, block, row_start, col_start, best, 0);
}

__attribute__((target("avx2")))
static inline LumPulseWinner lum_pulse_pairs_bounded_avx2(const int16_t row_corr[8], const int16_t col_corr[8],
                                                         const int32_t row_energy[8], const int32_t col_energy[8],
                                                         const int32_t block[8][8], int row_start, int col_start,
                                                         LumPulseWinner best, const LumPulseRange phi_ranges[8])
{
    return lum_pulse_pairs_search(row_corr, col_corr, row_energy, col_energy, block, row_start, col_start,
                                  best, 0, phi_ranges, 0, 0, 0, 0);
}

#ifdef LUM_PULSE_BOUNDS_COUNTER
__attribute__((target("avx2")))
static inline LumPulseWinner lum_pulse_pairs_bounded_count_avx2(const int16_t row_corr[8], const int16_t col_corr[8],
    const int32_t row_energy[8], const int32_t col_energy[8], const int32_t block[8][8], int row_start, int col_start,
    LumPulseWinner best, const LumPulseRange phi_ranges[8], unsigned *pruned)
{
    return lum_pulse_pairs_search(row_corr, col_corr, row_energy, col_energy, block, row_start, col_start,
                                  best, 0, phi_ranges, pruned, 0, 0, 0);
}
#endif

#endif
