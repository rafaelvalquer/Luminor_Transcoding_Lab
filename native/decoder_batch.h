#pragma once

#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

#include "bcg729/decoder.h"

enum { LUM_DECODE_BATCH_WIDTH = 8 };

typedef struct {
    bcg729DecoderChannelContextStruct *context;
    const uint8_t *payload;
    int16_t *pcm;
} LumDecodeLane;

typedef struct {
    bcg729DecoderChannelContextStruct *contexts[LUM_DECODE_BATCH_WIDTH];
    int16_t samples[10][LUM_DECODE_BATCH_WIDTH];
    int valid;
} LumDecodeHistory;

/* Returns whether this build can execute the eight-lane synthesis on this CPU. */
int lum_decode_batch_has_avx2(void);
int lum_decode_batch_uses_simd(unsigned count);

/* Decode up to eight active speech frames. Each lane must have its own
 * initialized context, a 10-byte G.729 payload, and an 80-sample PCM output.
 * Use bcg729Decoder for SID, comfort noise, and erased frames. */
void lum_decode_active_batch(const LumDecodeLane *lanes, unsigned count);

#ifdef LUM_POSTFILTER_SYNTHESIS_PAIRS
typedef struct {
    unsigned short_term;
    unsigned agc;
} LumPostFilterCoverage;

/* Decode and return executed SIMD subframe batches for each post-filter stage. */
LumPostFilterCoverage lum_decode_active_batch_postfilter_coverage(const LumDecodeLane *lanes, unsigned count);
#endif

/* Preserve synthesis history across calls with the same lanes. Initialize the
 * cache to zero and clear valid if an associated context advances outside
 * this entry point, is reset, or is destroyed. Returns one for a history hit. */
int lum_decode_active_batch_cached(const LumDecodeLane *lanes, unsigned count, LumDecodeHistory *history);

#ifdef __cplusplus
}
#endif
