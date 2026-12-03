#ifndef LUMINOR_PULSE_PAIRS_AVX2_H
#define LUMINOR_PULSE_PAIRS_AVX2_H

#include <immintrin.h>
#include <stdint.h>

typedef struct {
    int32_t square, energy;
    int row, column;
} LumPulseWinner;

#ifndef LUM_PULSE_FIRST
#define LUM_PULSE_FIRST 0
#endif

/* Four-pulse search uses two fixed pairs of tracks (0,1) and (1,2), each
 * revisited after switching the fourth track. Pack their 8x8 blocks once. */
static inline void lum_pack_pulse_tracks(const int32_t phi[40][40], int32_t blocks[2][8][8])
{
    for (int track = 0; track < 2; ++track) {
        for (int i = 0; i < 8; ++i) {
            for (int j = 0; j < 8; ++j) {
                blocks[track][i][j] = phi[track + 5 * i][track + 1 + 5 * j];
            }
        }
    }
}

/* With positive denominators, failing to beat the incumbent proves a pair
 * cannot beat any later winner. With nonpositive energies, keep the upstream
 * sequential comparisons even when that ratio interpretation is invalid. */
__attribute__((target("avx2")))
static inline LumPulseWinner lum_pulse_pairs_avx2(const int16_t row_corr[8], const int16_t col_corr[8],
                                                 const int32_t row_energy[8], const int32_t col_energy[8],
                                                 const int32_t block[8][8], int row_start, int col_start,
                                                 LumPulseWinner best, int use_first_contender)
{
    const __m128i col = _mm_loadu_si128((const __m128i *)col_corr);
    const __m256i col_base = _mm256_loadu_si256((const __m256i *)col_energy);
    const __m256i zero = _mm256_setzero_si256();
    for (int row = 0; row < 8; ++row) {
        const __m128i corr = _mm_add_epi16(_mm_set1_epi16(row_corr[row]), col);
        const __m256i wide_corr = _mm256_cvtepi16_epi32(corr);
        const __m256i squares = _mm256_mullo_epi32(wide_corr, wide_corr);
        const __m256i energy = _mm256_add_epi32(_mm256_set1_epi32(row_energy[row]),
            _mm256_add_epi32(col_base, _mm256_loadu_si256((const __m256i *)block[row])));

        unsigned contenders = 0xff;
        const int filtered = best.energy > 0 && _mm256_movemask_epi8(_mm256_cmpgt_epi32(energy, zero)) == -1;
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

#endif
