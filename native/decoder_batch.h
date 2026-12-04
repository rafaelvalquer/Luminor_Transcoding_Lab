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

/* Returns whether this build can execute the eight-lane synthesis on this CPU. */
int lum_decode_batch_has_avx2(void);

/* Decode up to eight active speech frames. Each lane must have its own
 * initialized context, a 10-byte G.729 payload, and an 80-sample PCM output.
 * Use bcg729Decoder for SID, comfort noise, and erased frames. */
void lum_decode_active_batch(const LumDecodeLane *lanes, unsigned count);

#ifdef __cplusplus
}
#endif
