/*
 * SPDX-License-Identifier: GPL-3.0-or-later
 *
 * The active-speech stages are adapted from bcg729 src/decoder.c.
 * Copyright (c) 2011-2019 Belledonne Communications SARL.
 *
 * The eight-lane synthesis is adapted from the Luminor EXP-067 prototype.
 */

#include "decoder_batch.h"
#include "luminor_runtime.h"

#include <assert.h>
#include <string.h>

#include "typedef.h"
#include "basicOperationsMacros.h"
#include "decodeAdaptativeCodeVector.h"
#include "decodeFixedCodeVector.h"
#include "decodeGains.h"
#include "decodeLSP.h"
#include "interpolateqLSP.h"
#include "LPSynthesisFilter.h"
#include "postFilter.h"
#include "postProcessing.h"
#include "qLSP2LP.h"
#include "utils.h"

#if defined(LUM_DECODER_BATCH_AVX2) && LUM_DECODER_BATCH_AVX2 && \
    (defined(__i386__) || defined(__x86_64__)) && (defined(__GNUC__) || defined(__clang__))
#define LUM_DECODER_HAS_AVX2_KERNEL 1
#include <immintrin.h>
#ifdef LUM_DECODER_SYNTHESIS_PAIRS
#include "decoder_synthesis_pairs_avx2.h"
_Static_assert(L_SUBFRAME == 40 && NB_LSP_COEFF == 10, "unexpected paired synthesis geometry");
#endif
#ifdef LUM_POSTFILTER_SYNTHESIS_PAIRS
#include "postfilter_batch.h"
#endif
#ifdef LUM_POSTFILTER_AGC_SIMD
#include "postfilter_agc_avx2.h"
_Static_assert(LUM_AGC_LANES == (int)LUM_DECODE_BATCH_WIDTH && LUM_AGC_SAMPLES == L_SUBFRAME,
    "AGC geometry must match the decoder batch");
#endif
#endif

_Static_assert(L_FRAME == 2 * L_SUBFRAME, "the active decoder expects two subframes");

typedef struct {
    uint16_t parameters[NB_PARAMETERS];
    word16_t lp[2 * NB_LSP_COEFF];
    int16_t pitch_delay;
    uint8_t parity_error;
} ActiveFrame;

static void begin_active_frame(const LumDecodeLane *lane, ActiveFrame *frame)
{
    bcg729DecoderChannelContextStruct *context = lane->context;
    word16_t qlsp[NB_LSP_COEFF];
    word16_t interpolated_qlsp[NB_LSP_COEFF];

    parametersBitStream2Array(lane->payload, frame->parameters);
    context->previousFrameIsActiveFlag = 1;
    context->CNGpseudoRandomSeed = CNG_DTX_RANDOM_SEED_INIT;

    decodeLSP(context, frame->parameters, qlsp, 0);
    interpolateqLSP(context->previousqLSP, qlsp, interpolated_qlsp);
    memcpy(context->previousqLSP, qlsp, sizeof(qlsp));
    qLSP2LP(interpolated_qlsp, frame->lp);
    qLSP2LP(qlsp, frame->lp + NB_LSP_COEFF);

    frame->parity_error = (uint8_t)(computeParity(frame->parameters[4]) ^ frame->parameters[5]);
    frame->pitch_delay = 0;
}

static void prepare_subframe(bcg729DecoderChannelContextStruct *context, ActiveFrame *frame, int subframe)
{
    const int offset = subframe * L_SUBFRAME;
    const int pitch_parameter = subframe == 0 ? 4 : 10;
    const int codebook_parameter = subframe == 0 ? 6 : 11;
    word16_t fixed_codebook[L_SUBFRAME];
    word16_t *excitation = context->excitationVector + L_PAST_EXCITATION + offset;

    decodeAdaptativeCodeVector(context, offset, frame->parameters[pitch_parameter],
        frame->parity_error, 0, &frame->pitch_delay, excitation);
    decodeFixedCodeVector(frame->parameters[codebook_parameter + 1],
        frame->parameters[codebook_parameter], frame->pitch_delay,
        context->boundedAdaptativeCodebookGain, fixed_codebook);
    decodeGains(context, frame->parameters[codebook_parameter + 2],
        frame->parameters[codebook_parameter + 3], fixed_codebook, 0,
        &context->adaptativeCodebookGain, &context->fixedCodebookGain);

    context->boundedAdaptativeCodebookGain = context->adaptativeCodebookGain;
    if (context->boundedAdaptativeCodebookGain > BOUNDED_PITCH_GAIN_MAX) {
        context->boundedAdaptativeCodebookGain = BOUNDED_PITCH_GAIN_MAX;
    }
    if (context->boundedAdaptativeCodebookGain < BOUNDED_PITCH_GAIN_MIN) {
        context->boundedAdaptativeCodebookGain = BOUNDED_PITCH_GAIN_MIN;
    }

    for (int sample = 0; sample < L_SUBFRAME; ++sample) {
        /* Preserve upstream eq. 75 arithmetic and rounding. */
        excitation[sample] = (word16_t)SATURATE(PSHR(ADD32(
            MULT16_16(excitation[sample], context->adaptativeCodebookGain),
            MULT16_16(fixed_codebook[sample], context->fixedCodebookGain)), 14), MAXINT16);
    }
}

static void synthesize_scalar(const LumDecodeLane *lanes, ActiveFrame *frames, unsigned count, int subframe)
{
    LUM_SCOPE(P_SYNTH);
    const int offset = subframe * L_SUBFRAME;
    for (unsigned lane = 0; lane < count; ++lane) {
        bcg729DecoderChannelContextStruct *context = lanes[lane].context;
        LPSynthesisFilter(context->excitationVector + L_PAST_EXCITATION + offset,
            frames[lane].lp + subframe * NB_LSP_COEFF,
            context->reconstructedSpeech + NB_LSP_COEFF + offset);
    }
}

#ifdef LUM_DECODER_HAS_AVX2_KERNEL
_Static_assert(LUM_DECODE_BATCH_WIDTH == 8, "AVX2 uses eight 32-bit lanes");

typedef struct {
    word16_t excitation[L_SUBFRAME][LUM_DECODE_BATCH_WIDTH];
    word16_t lp[NB_LSP_COEFF][LUM_DECODE_BATCH_WIDTH];
    word16_t reconstructed[NB_LSP_COEFF + L_SUBFRAME][LUM_DECODE_BATCH_WIDTH];
} SynthesisSoa;

static void pack_synthesis_inputs(SynthesisSoa *soa, const LumDecodeLane *lanes, const ActiveFrame *frames,
    int subframe, int pack_history, unsigned count)
{
    LUM_SCOPE(P_TRANSPOSE);
    const int offset = subframe * L_SUBFRAME;
    for (unsigned lane = 0; lane < count; ++lane) {
        const bcg729DecoderChannelContextStruct *context = lanes[lane].context;
        const word16_t *excitation = context->excitationVector + L_PAST_EXCITATION + offset;
        const word16_t *lp = frames[lane].lp + subframe * NB_LSP_COEFF;
        const word16_t *history = context->reconstructedSpeech + offset;
        for (int sample = 0; sample < L_SUBFRAME; ++sample) {
            soa->excitation[sample][lane] = excitation[sample];
        }
        for (int tap = 0; tap < NB_LSP_COEFF; ++tap) {
            soa->lp[tap][lane] = lp[tap];
            if (pack_history) soa->reconstructed[tap][lane] = history[tap];
        }
    }
}

#ifndef LUM_DECODER_SYNTHESIS_PAIRS
__attribute__((target("avx2")))
static void run_synthesis_avx2(SynthesisSoa *soa)
{
    const __m256i rounding = _mm256_set1_epi32(2048);
    for (int sample = 0; sample < L_SUBFRAME; ++sample) {
        const __m128i excitation = _mm_loadu_si128((const __m128i *)soa->excitation[sample]);
        __m256i accumulator = _mm256_slli_epi32(_mm256_cvtepi16_epi32(excitation), 12);
        for (int tap = 0; tap < NB_LSP_COEFF; ++tap) {
            const __m128i lp = _mm_loadu_si128((const __m128i *)soa->lp[tap]);
            const __m128i previous = _mm_loadu_si128(
                (const __m128i *)soa->reconstructed[NB_LSP_COEFF + sample - tap - 1]);
            accumulator = _mm256_sub_epi32(accumulator,
                _mm256_mullo_epi32(_mm256_cvtepi16_epi32(lp), _mm256_cvtepi16_epi32(previous)));
        }
        /* Each lane retains the low 32 bits before rounding, shift and saturation. */
        const __m256i shifted = _mm256_srai_epi32(_mm256_add_epi32(accumulator, rounding), 12);
        const __m128i packed = _mm_packs_epi32(
            _mm256_castsi256_si128(shifted), _mm256_extracti128_si256(shifted, 1));
        _mm_storeu_si128((__m128i *)soa->reconstructed[NB_LSP_COEFF + sample], packed);
    }
}
#endif

static void scatter_synthesis_outputs(const LumDecodeLane *lanes, const SynthesisSoa *soa, int subframe,
    unsigned count)
{
    LUM_SCOPE(P_SOA_SCATTER);
    const int offset = subframe * L_SUBFRAME;
    for (unsigned lane = 0; lane < count; ++lane) {
        word16_t *output = lanes[lane].context->reconstructedSpeech + NB_LSP_COEFF + offset;
        for (int sample = 0; sample < L_SUBFRAME; ++sample) {
            output[sample] = soa->reconstructed[NB_LSP_COEFF + sample][lane];
        }
    }
}

static void synthesize_soa(const LumDecodeLane *lanes, const ActiveFrame *frames, int subframe,
    LumDecodeHistory *history, unsigned count)
{
    /* This ablation packs and scatters each subframe. The existing decoder's
     * AoS history remains authoritative even when batches or lane order change. */
    SynthesisSoa soa;
#ifdef LUM_DECODER_SYNTHESIS_PARTIAL
    if (count < LUM_DECODE_BATCH_WIDTH) memset(&soa, 0, sizeof(soa));
#endif
    const int reuse = history && history->valid;
    pack_synthesis_inputs(&soa, lanes, frames, subframe, !reuse, count);
    if (reuse) memcpy(soa.reconstructed, history->samples, sizeof(history->samples));
    {
        LUM_SCOPE(P_SYNTH);
#ifdef LUM_DECODER_SYNTHESIS_PAIRS
        lum_synthesis_pairs(soa.excitation, soa.lp, soa.reconstructed);
#else
        run_synthesis_avx2(&soa);
#endif
    }
    scatter_synthesis_outputs(lanes, &soa, subframe, count);
    if (history) {
        LUM_SCOPE(P_SOA_STATE);
        memcpy(history->samples, soa.reconstructed + L_SUBFRAME, sizeof(history->samples));
        history->valid = 1;
    }
}
#endif

static void complete_subframe(const LumDecodeLane *lane, ActiveFrame *frame, int subframe)
{
    bcg729DecoderChannelContextStruct *context = lane->context;
    const int offset = subframe * L_SUBFRAME;
    word16_t post_filtered[L_SUBFRAME];

    postFilter(context, frame->lp + subframe * NB_LSP_COEFF,
        context->reconstructedSpeech + NB_LSP_COEFF + offset, frame->pitch_delay, offset, post_filtered);
    postProcessing(context, post_filtered);
    memcpy(lane->pcm + offset, post_filtered, sizeof(post_filtered));
}

#if defined(LUM_DECODER_HAS_AVX2_KERNEL) && defined(LUM_POSTFILTER_SYNTHESIS_PAIRS)
#ifdef LUM_POSTFILTER_AGC_SIMD
static void complete_subframe_agc(const LumDecodeLane *lanes, SynthesisSoa *soa, int offset, unsigned count)
{
    word16_t scaling[LUM_DECODE_BATCH_WIDTH] = {0};
    word16_t gain[LUM_DECODE_BATCH_WIDTH] = {0};
    uint8_t energy_mask = 0;
    for (unsigned lane = 0; lane < count; ++lane) {
        bcg729DecoderChannelContextStruct *context = lanes[lane].context;
        for (int sample = 0; sample < L_SUBFRAME; ++sample) {
            context->shortTermFilteredResidualSignal[sample] = soa->reconstructed[NB_LSP_COEFF + sample][lane];
        }
        if (lum_prepare_postfilter_agc(context, context->reconstructedSpeech + NB_LSP_COEFF + offset,
                &scaling[lane])) {
            energy_mask |= (uint8_t)(1u << lane);
        }
        gain[lane] = context->previousAdaptativeGain;
    }

    /* Tilt input is dead after synthesis. Reuse its storage for PCM. */
    lum_postfilter_agc_avx2(soa->reconstructed + NB_LSP_COEFF, scaling, energy_mask, gain, soa->excitation);

    for (unsigned lane = 0; lane < count; ++lane) {
        bcg729DecoderChannelContextStruct *context = lanes[lane].context;
        word16_t *pcm = lanes[lane].pcm + offset;
        for (int sample = 0; sample < L_SUBFRAME; ++sample) {
            pcm[sample] = soa->excitation[sample][lane];
        }
        lum_finish_postfilter_agc(context, offset, gain[lane]);
        postProcessing(context, pcm);
    }
}
#endif

static LumPostFilterCoverage complete_subframe_short_term(const LumDecodeLane *lanes, ActiveFrame *frames, int subframe,
    unsigned count)
{
    const int offset = subframe * L_SUBFRAME;
    LumPostFilterInput input[LUM_DECODE_BATCH_WIDTH];
    SynthesisSoa soa;
    int all_safe = 1;

    for (unsigned lane = 0; lane < count; ++lane) {
        bcg729DecoderChannelContextStruct *context = lanes[lane].context;
        lum_prepare_postfilter(context, frames[lane].lp + subframe * NB_LSP_COEFF,
            context->reconstructedSpeech + NB_LSP_COEFF + offset, frames[lane].pitch_delay, offset,
            &input[lane]);
        int32_t coefficient_sum = 0;
        for (int tap = 0; tap < NB_LSP_COEFF; ++tap) {
            const int32_t coefficient = input[lane].coefficients[tap];
            coefficient_sum += coefficient < 0 ? -coefficient : coefficient;
        }
        /* Bound every signed scalar prefix, including the Q12 rounding addition. */
        all_safe &= coefficient_sum <= (INT32_MAX - 2048) / 32768 - 4096;
    }

    if (all_safe) {
#ifdef LUM_DECODER_SYNTHESIS_PARTIAL
        /* Inactive columns contain zero input, coefficients and history. */
        if (count < LUM_DECODE_BATCH_WIDTH) memset(&soa, 0, sizeof(soa));
#endif
        for (unsigned lane = 0; lane < count; ++lane) {
            const word16_t *history = lanes[lane].context->shortTermFilteredResidualSignal - NB_LSP_COEFF;
            for (int tap = 0; tap < NB_LSP_COEFF; ++tap) {
                soa.lp[tap][lane] = input[lane].coefficients[tap];
                soa.reconstructed[tap][lane] = history[tap];
            }
            for (int sample = 0; sample < L_SUBFRAME; ++sample) {
                soa.excitation[sample][lane] = input[lane].tilt[sample];
            }
        }
        lum_synthesis_pairs(soa.excitation, soa.lp, soa.reconstructed);
#ifdef LUM_POSTFILTER_AGC_SIMD
        complete_subframe_agc(lanes, &soa, offset, count);
        return (LumPostFilterCoverage){.short_term = 1, .agc = 1};
#endif
    }

    for (unsigned lane = 0; lane < count; ++lane) {
        bcg729DecoderChannelContextStruct *context = lanes[lane].context;
        word16_t *short_term = context->shortTermFilteredResidualSignal;
        if (all_safe) {
            for (int sample = 0; sample < L_SUBFRAME; ++sample) {
                short_term[sample] = soa.reconstructed[NB_LSP_COEFF + sample][lane];
            }
        } else {
            synthesisFilter(input[lane].tilt, input[lane].coefficients, short_term);
        }
        word16_t *pcm = lanes[lane].pcm + offset;
        lum_finish_postfilter(context, context->reconstructedSpeech + NB_LSP_COEFF + offset, offset, pcm);
        postProcessing(context, pcm);
    }
    return (LumPostFilterCoverage){.short_term = (unsigned)all_safe};
}
#endif

static void finish_active_frame(bcg729DecoderChannelContextStruct *context)
{
    memmove(context->excitationVector, context->excitationVector + L_FRAME,
        L_PAST_EXCITATION * sizeof(word16_t));
    memcpy(context->reconstructedSpeech, context->reconstructedSpeech + L_FRAME,
        NB_LSP_COEFF * sizeof(word16_t));
}

int lum_decode_batch_has_avx2(void)
{
#ifdef LUM_DECODER_HAS_AVX2_KERNEL
    return __builtin_cpu_supports("avx2") != 0;
#else
    return 0;
#endif
}

int lum_decode_batch_uses_simd(unsigned count)
{
#ifdef LUM_DECODER_SYNTHESIS_PARTIAL
    return count >= 4 && count <= LUM_DECODE_BATCH_WIDTH && lum_decode_batch_has_avx2();
#else
    return count == LUM_DECODE_BATCH_WIDTH && lum_decode_batch_has_avx2();
#endif
}

#ifdef LUM_POSTFILTER_SYNTHESIS_PAIRS
static int decode_active_batch(const LumDecodeLane *lanes, unsigned count, LumDecodeHistory *history,
    LumPostFilterCoverage *coverage)
#else
int lum_decode_active_batch_cached(const LumDecodeLane *lanes, unsigned count, LumDecodeHistory *history)
#endif
{
    assert(count <= LUM_DECODE_BATCH_WIDTH);
    LUM_SCOPE(P_DECODE);
    ActiveFrame frames[LUM_DECODE_BATCH_WIDTH];
    int cache_hit = 0;
#ifdef LUM_POSTFILTER_SYNTHESIS_PAIRS
    if (coverage) *coverage = (LumPostFilterCoverage){0};
#endif
#ifdef LUM_DECODER_HAS_AVX2_KERNEL
    const int use_soa = lum_decode_batch_uses_simd(count);
    _Static_assert(NB_LSP_COEFF == 10, "cached history stores ten LPC samples");
    if (history && use_soa && count == LUM_DECODE_BATCH_WIDTH) {
        cache_hit = history->valid;
        for (unsigned lane = 0; lane < LUM_DECODE_BATCH_WIDTH; ++lane) {
            cache_hit &= history->contexts[lane] == lanes[lane].context;
            history->contexts[lane] = lanes[lane].context;
        }
        history->valid = cache_hit;
    } else if (history) {
        history->valid = 0;
    }
#else
    if (history) history->valid = 0;
#endif

    {
        LUM_SCOPE(P_PREP);
        for (unsigned lane = 0; lane < count; ++lane) {
            begin_active_frame(&lanes[lane], &frames[lane]);
        }
    }
    for (int subframe = 0; subframe < 2; ++subframe) {
        {
            LUM_SCOPE(P_PREP);
            for (unsigned lane = 0; lane < count; ++lane) {
                prepare_subframe(lanes[lane].context, &frames[lane], subframe);
            }
        }
#ifdef LUM_DECODER_HAS_AVX2_KERNEL
        if (use_soa) {
#ifdef LUM_DECODER_SYNTHESIS_PARTIAL
            synthesize_soa(lanes, frames, subframe, count == LUM_DECODE_BATCH_WIDTH ? history : NULL, count);
#else
            synthesize_soa(lanes, frames, subframe, history, LUM_DECODE_BATCH_WIDTH);
#endif
        } else
#endif
        {
            synthesize_scalar(lanes, frames, count, subframe);
        }
        {
            LUM_SCOPE(P_POSTFILTER);
#if defined(LUM_DECODER_HAS_AVX2_KERNEL) && defined(LUM_POSTFILTER_SYNTHESIS_PAIRS)
            if (use_soa) {
#ifdef LUM_DECODER_SYNTHESIS_PARTIAL
                const LumPostFilterCoverage invoked = complete_subframe_short_term(lanes, frames, subframe, count);
#else
                const LumPostFilterCoverage invoked = complete_subframe_short_term(lanes, frames, subframe,
                    LUM_DECODE_BATCH_WIDTH);
#endif
                if (coverage) {
                    coverage->short_term += invoked.short_term;
                    coverage->agc += invoked.agc;
                }
            } else
#endif
            {
                for (unsigned lane = 0; lane < count; ++lane) {
                    complete_subframe(&lanes[lane], &frames[lane], subframe);
                }
            }
        }
    }
    {
        LUM_SCOPE(P_SOA_STATE);
        for (unsigned lane = 0; lane < count; ++lane) {
            finish_active_frame(lanes[lane].context);
        }
    }
    return cache_hit;
}

#ifdef LUM_POSTFILTER_SYNTHESIS_PAIRS
int lum_decode_active_batch_cached(const LumDecodeLane *lanes, unsigned count, LumDecodeHistory *history)
{
    return decode_active_batch(lanes, count, history, NULL);
}

LumPostFilterCoverage lum_decode_active_batch_postfilter_coverage(const LumDecodeLane *lanes, unsigned count)
{
    LumPostFilterCoverage coverage;
    (void)decode_active_batch(lanes, count, NULL, &coverage);
    return coverage;
}
#endif

void lum_decode_active_batch(const LumDecodeLane *lanes, unsigned count)
{
    (void)lum_decode_active_batch_cached(lanes, count, NULL);
}
