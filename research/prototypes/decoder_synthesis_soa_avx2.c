/*
 * Luminor Transcoding Lab — EXP-067 prototype
 * Exact AVX2 SoA kernel for the bcg729 LPSynthesisFilter recurrence.
 *
 * Standalone microbenchmark only. It does not patch or replace bcg729.
 * Build: gcc -O3 -std=c11 research/prototypes/decoder_synthesis_soa_avx2.c -o exp067
 */
#include <immintrin.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

#if !defined(__GNUC__) && !defined(__clang__)
#error "This prototype currently requires GCC or Clang target attributes."
#endif

#define CHANNELS 8
#define FRAME_SAMPLES 40
#define LPC_ORDER 10
#define INPUT_FRAMES 16
#define CORRECTNESS_TRIALS 20000
#define BENCH_ITERATIONS 50000
#define BENCH_ROUNDS 7

static inline int32_t signed32_from_bits(uint32_t bits) {
    if (bits <= INT32_MAX) return (int32_t)bits;
    return -1 - (int32_t)(UINT32_MAX - bits);
}

/* Same two's-complement floor shift used by the lab's fixed-point helpers. */
static inline int32_t floor_shift32(int32_t value, unsigned shift) {
    const uint32_t biased = (uint32_t)value + UINT32_C(2147483648);
    return (int32_t)(biased >> shift) - (int32_t)(UINT32_C(2147483648) >> shift);
}

static inline int16_t saturate16(int32_t value) {
    if (value > 32767) value = 32767;
    if (value < -32768) value = -32768;
    return (int16_t)value;
}

/*
 * Scalar reference matching LPSynthesisFilter:
 * acc = excitation << 12 - sum(LPC[j] * reconstructedSpeech[-j-1])
 * output = SATURATE(PSHR(acc, 12)).
 * The accumulator is explicitly modulo 2^32 to avoid C signed-overflow UB.
 */
__attribute__((noinline))
static void synthesize_scalar_aos(
    const int16_t excitation[CHANNELS][FRAME_SAMPLES],
    const int16_t lpc[CHANNELS][LPC_ORDER],
    int16_t reconstructed[CHANNELS][LPC_ORDER + FRAME_SAMPLES]) {

    for (int channel = 0; channel < CHANNELS; ++channel) {
        for (int sample = 0; sample < FRAME_SAMPLES; ++sample) {
            uint32_t accumulator = (uint32_t)((int32_t)excitation[channel][sample] * 4096);
            for (int tap = 0; tap < LPC_ORDER; ++tap) {
                const int16_t previous = reconstructed[channel][LPC_ORDER + sample - tap - 1];
                accumulator -= (uint32_t)(int32_t)lpc[channel][tap] * (uint32_t)(int32_t)previous;
            }
            const int32_t rounded = floor_shift32(signed32_from_bits(accumulator + UINT32_C(2048)), 12);
            reconstructed[channel][LPC_ORDER + sample] = saturate16(rounded);
        }
        memmove(reconstructed[channel], reconstructed[channel] + FRAME_SAMPLES,
                LPC_ORDER * sizeof(int16_t));
    }
}

/*
 * Eight independent calls occupy the eight AVX2 lanes. The per-channel tap
 * order and 32-bit wrap/round/saturate semantics are unchanged.
 * Decoder history remains persistent in SoA layout between frames.
 */
__attribute__((target("avx2"), noinline))
static void synthesize_avx2_soa(
    const int16_t excitation[FRAME_SAMPLES][CHANNELS],
    const int16_t lpc[LPC_ORDER][CHANNELS],
    int16_t reconstructed[LPC_ORDER + FRAME_SAMPLES][CHANNELS]) {

    const __m256i rounding = _mm256_set1_epi32(2048);

    for (int sample = 0; sample < FRAME_SAMPLES; ++sample) {
        const __m128i excitation16 = _mm_loadu_si128((const __m128i *)excitation[sample]);
        __m256i accumulator = _mm256_slli_epi32(_mm256_cvtepi16_epi32(excitation16), 12);

        for (int tap = 0; tap < LPC_ORDER; ++tap) {
            const __m128i coefficient16 = _mm_loadu_si128((const __m128i *)lpc[tap]);
            const __m128i previous16 = _mm_loadu_si128(
                (const __m128i *)reconstructed[LPC_ORDER + sample - tap - 1]);
            const __m256i coefficient32 = _mm256_cvtepi16_epi32(coefficient16);
            const __m256i previous32 = _mm256_cvtepi16_epi32(previous16);
            accumulator = _mm256_sub_epi32(
                accumulator, _mm256_mullo_epi32(coefficient32, previous32));
        }

        const __m256i rounded = _mm256_add_epi32(accumulator, rounding);
        const __m256i shifted = _mm256_srai_epi32(rounded, 12);
        const __m128i low = _mm256_castsi256_si128(shifted);
        const __m128i high = _mm256_extracti128_si256(shifted, 1);
        const __m128i packed = _mm_packs_epi32(low, high);
        _mm_storeu_si128((__m128i *)reconstructed[LPC_ORDER + sample], packed);
    }

    /* Preserve the final ten reconstructed samples as the next-frame history. */
    for (int history_sample = 0; history_sample < LPC_ORDER; ++history_sample) {
        memcpy(reconstructed[history_sample], reconstructed[FRAME_SAMPLES + history_sample],
               CHANNELS * sizeof(int16_t));
    }
}

static uint32_t random_state = UINT32_C(0x9e3779b9);
static uint32_t random_u32(void) {
    random_state ^= random_state << 13;
    random_state ^= random_state >> 17;
    random_state ^= random_state << 5;
    return random_state;
}

static double cpu_seconds(void) {
    return (double)clock() / (double)CLOCKS_PER_SEC;
}

static void transpose_inputs(
    const int16_t excitation_aos[CHANNELS][FRAME_SAMPLES],
    const int16_t lpc_aos[CHANNELS][LPC_ORDER],
    int16_t excitation_soa[FRAME_SAMPLES][CHANNELS],
    int16_t lpc_soa[LPC_ORDER][CHANNELS]) {
    for (int sample = 0; sample < FRAME_SAMPLES; ++sample)
        for (int channel = 0; channel < CHANNELS; ++channel)
            excitation_soa[sample][channel] = excitation_aos[channel][sample];
    for (int tap = 0; tap < LPC_ORDER; ++tap)
        for (int channel = 0; channel < CHANNELS; ++channel)
            lpc_soa[tap][channel] = lpc_aos[channel][tap];
}

static void transpose_output(
    const int16_t reconstructed_soa[LPC_ORDER + FRAME_SAMPLES][CHANNELS],
    int16_t output_aos[CHANNELS][FRAME_SAMPLES]) {
    for (int sample = 0; sample < FRAME_SAMPLES; ++sample)
        for (int channel = 0; channel < CHANNELS; ++channel)
            output_aos[channel][sample] = reconstructed_soa[LPC_ORDER + sample][channel];
}

int main(void) {
    __builtin_cpu_init();
    if (!__builtin_cpu_supports("avx2")) {
        puts("SKIP: AVX2 is not available on this CPU.");
        return 0;
    }

    int16_t excitation_frames[INPUT_FRAMES][CHANNELS][FRAME_SAMPLES];
    int16_t lpc_frames[INPUT_FRAMES][CHANNELS][LPC_ORDER];
    int16_t excitation_soa[FRAME_SAMPLES][CHANNELS];
    int16_t lpc_soa[LPC_ORDER][CHANNELS];
    int16_t reconstructed_scalar[CHANNELS][LPC_ORDER + FRAME_SAMPLES];
    int16_t reconstructed_soa[LPC_ORDER + FRAME_SAMPLES][CHANNELS];
    int16_t reconstructed_initial[CHANNELS][LPC_ORDER];
    int16_t output_scalar[CHANNELS][FRAME_SAMPLES];
    int16_t output_soa[CHANNELS][FRAME_SAMPLES];

    /* Exact differential test with full-range int16 excitation, LPC and state. */
    for (int trial = 0; trial < CORRECTNESS_TRIALS; ++trial) {
        for (int channel = 0; channel < CHANNELS; ++channel) {
            for (int sample = 0; sample < FRAME_SAMPLES; ++sample)
                excitation_frames[0][channel][sample] = (int16_t)random_u32();
            for (int tap = 0; tap < LPC_ORDER; ++tap) {
                lpc_frames[0][channel][tap] = (int16_t)random_u32();
                reconstructed_initial[channel][tap] = (int16_t)random_u32();
            }
        }

        for (int channel = 0; channel < CHANNELS; ++channel)
            memcpy(reconstructed_scalar[channel], reconstructed_initial[channel], LPC_ORDER * sizeof(int16_t));
        for (int tap = 0; tap < LPC_ORDER; ++tap)
            for (int channel = 0; channel < CHANNELS; ++channel)
                reconstructed_soa[tap][channel] = reconstructed_initial[channel][tap];

        transpose_inputs(excitation_frames[0], lpc_frames[0], excitation_soa, lpc_soa);
        synthesize_scalar_aos(excitation_frames[0], lpc_frames[0], reconstructed_scalar);
        synthesize_avx2_soa(excitation_soa, lpc_soa, reconstructed_soa);
        transpose_output(reconstructed_soa, output_soa);

        for (int channel = 0; channel < CHANNELS; ++channel) {
            for (int sample = 0; sample < FRAME_SAMPLES; ++sample) {
                output_scalar[channel][sample] = reconstructed_scalar[channel][LPC_ORDER + sample];
                if (output_scalar[channel][sample] != output_soa[channel][sample]) {
                    fprintf(stderr,
                        "PCM mismatch: trial=%d channel=%d sample=%d scalar=%d avx2=%d\n",
                        trial, channel, sample, output_scalar[channel][sample], output_soa[channel][sample]);
                    return 1;
                }
            }
            for (int tap = 0; tap < LPC_ORDER; ++tap) {
                if (reconstructed_scalar[channel][tap] != reconstructed_soa[tap][channel]) {
                    fprintf(stderr,
                        "State mismatch: trial=%d channel=%d tap=%d scalar=%d avx2=%d\n",
                        trial, channel, tap, reconstructed_scalar[channel][tap], reconstructed_soa[tap][channel]);
                    return 1;
                }
            }
        }
    }
    printf("PASS: %d randomized 8-channel frames; PCM and persistent history match exactly.\n",
           CORRECTNESS_TRIALS);

    /* Prepare varied input frames so the compiler cannot hoist input transposes. */
    for (int frame = 0; frame < INPUT_FRAMES; ++frame) {
        for (int channel = 0; channel < CHANNELS; ++channel) {
            for (int sample = 0; sample < FRAME_SAMPLES; ++sample)
                excitation_frames[frame][channel][sample] = (int16_t)random_u32();
            for (int tap = 0; tap < LPC_ORDER; ++tap)
                lpc_frames[frame][channel][tap] = (int16_t)random_u32();
        }
    }
    for (int channel = 0; channel < CHANNELS; ++channel)
        for (int tap = 0; tap < LPC_ORDER; ++tap)
            reconstructed_initial[channel][tap] = (int16_t)random_u32();

    volatile uint64_t sink = 0;
    for (int round = 0; round < BENCH_ROUNDS; ++round) {
        for (int channel = 0; channel < CHANNELS; ++channel)
            memcpy(reconstructed_scalar[channel], reconstructed_initial[channel], LPC_ORDER * sizeof(int16_t));

        double start = cpu_seconds();
        for (int iteration = 0; iteration < BENCH_ITERATIONS; ++iteration) {
            const int frame = iteration & (INPUT_FRAMES - 1);
            synthesize_scalar_aos(excitation_frames[frame], lpc_frames[frame], reconstructed_scalar);
            for (int channel = 0; channel < CHANNELS; ++channel)
                for (int sample = 0; sample < FRAME_SAMPLES; ++sample)
                    output_scalar[channel][sample] = reconstructed_scalar[channel][LPC_ORDER + sample];
            sink += (uint16_t)output_scalar[iteration & 7][iteration % FRAME_SAMPLES];
        }
        const double scalar_elapsed = cpu_seconds() - start;

        for (int tap = 0; tap < LPC_ORDER; ++tap)
            for (int channel = 0; channel < CHANNELS; ++channel)
                reconstructed_soa[tap][channel] = reconstructed_initial[channel][tap];

        start = cpu_seconds();
        for (int iteration = 0; iteration < BENCH_ITERATIONS; ++iteration) {
            const int frame = iteration & (INPUT_FRAMES - 1);
            transpose_inputs(excitation_frames[frame], lpc_frames[frame], excitation_soa, lpc_soa);
            synthesize_avx2_soa(excitation_soa, lpc_soa, reconstructed_soa);
            transpose_output(reconstructed_soa, output_soa);
            sink += (uint16_t)output_soa[iteration & 7][iteration % FRAME_SAMPLES];
        }
        const double avx2_elapsed = cpu_seconds() - start;

        const double scalar_ns = scalar_elapsed * 1e9 / BENCH_ITERATIONS;
        const double avx2_ns = avx2_elapsed * 1e9 / BENCH_ITERATIONS;
        printf("round %d: scalar AoS %.1f ns/8ch-frame; AVX2 SoA + input/output transpose %.1f ns; speedup %.2fx\n",
               round + 1, scalar_ns, avx2_ns, scalar_elapsed / avx2_elapsed);
    }
    printf("sink=%llu\n", (unsigned long long)sink);
    puts("NOTE: decoder history stays in SoA across frames; this is not a full decoder benchmark.");
    return 0;
}
