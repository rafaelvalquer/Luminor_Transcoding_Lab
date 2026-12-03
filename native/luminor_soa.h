#pragma once

#include <bcg729/encoder.h>

#ifdef __cplusplus
extern "C" {
#endif

typedef struct {
    bcg729EncoderChannelContextStruct *encoder[16];
    const int16_t *input[16];
    uint8_t *output[16];
    int count;
    int slot;
    int lags;
    int16_t history[3][80][16];
} LuminorSoaBatch;

/* Bind one stable group of channels. Each channel belongs to just one batch. */
void luminor_soa_init(LuminorSoaBatch *batch);
void luminor_soa_encode(LuminorSoaBatch *batch, uint8_t lengths[16]);

#ifdef __cplusplus
}
#endif
