/* SPDX-License-Identifier: GPL-3.0-or-later */
#pragma once

#include "typedef.h"

typedef struct {
    word16_t coefficients[NB_LSP_COEFF];
    word16_t tilt[L_SUBFRAME];
} LumPostFilterInput;

/* Experimental stages generated from the pinned bcg729 postFilter body. */
void lum_prepare_postfilter(bcg729DecoderChannelContextStruct *context, word16_t *lp,
    word16_t *speech, int16_t pitch, int subframe, LumPostFilterInput *input);
void lum_finish_postfilter(bcg729DecoderChannelContextStruct *context, word16_t *speech,
    int subframe, word16_t *output);

#ifdef LUM_POSTFILTER_AGC_SIMD
/* Advance short-term history and compute the scalar gain setup. Returns zero
 * for zero filtered energy, which bypasses the recurrence. */
int lum_prepare_postfilter_agc(bcg729DecoderChannelContextStruct *context, word16_t *speech,
    word16_t *scaling);
void lum_finish_postfilter_agc(bcg729DecoderChannelContextStruct *context, int subframe, word16_t gain);
#endif
