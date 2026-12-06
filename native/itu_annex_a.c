#include <bcg729/decoder.h>
#include <bcg729/encoder.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

#ifdef LAB_DECODER_BATCH
#include "decoder_batch.h"
#endif
#ifdef LUM_PULSE_BOUNDS_COUNTER
#include <inttypes.h>
void lum_fixed_pulse_bound_counts(uint64_t *offered, uint64_t *pruned);
#endif
#ifdef LUM_PULSE_GRAM_COUNTER
#include <inttypes.h>
void lum_fixed_pulse_gram_counts(uint64_t *offered, uint64_t *certified);
#endif
#ifdef LUM_PULSE_PASS_COUNTER
#include <inttypes.h>
#include "pulse_pass_observation.h"
#endif
#ifdef LUM_PULSE_SEED_COUNTER
#include <inttypes.h>
void lum_fixed_pulse_seed_counts(uint64_t *passes, uint64_t *seeded, uint64_t *replays, uint64_t *scalar_candidates);
#endif

enum { FRAME_SAMPLES = 80, PCM_BYTES = 160, PAYLOAD_BYTES = 10 };

static int encode(FILE *input, FILE *output) {
    bcg729EncoderChannelContextStruct *codec = initBcg729EncoderChannel(0);
    if (!codec) return 0;
    uint8_t bytes[PCM_BYTES], payload[PAYLOAD_BYTES];
    int16_t samples[FRAME_SAMPLES];
    size_t count;
    int ok = 1;
    while ((count = fread(bytes, 1, sizeof bytes, input)) != 0) {
        if (count != sizeof bytes) {
            ok = 0;
            break;
        }
        for (size_t i = 0; i < FRAME_SAMPLES; ++i) {
            int32_t value = bytes[2 * i] + ((int32_t)bytes[2 * i + 1] << 8);
            samples[i] = (int16_t)(value <= INT16_MAX ? value : value - 65536);
        }
        uint8_t length = 0;
        bcg729Encoder(codec, samples, payload, &length);
        if (length != sizeof payload || fwrite(payload, 1, length, output) != length) {
            ok = 0;
            break;
        }
    }
    closeBcg729EncoderChannel(codec);
    return ok && !ferror(input);
}

static int decode(FILE *input, FILE *output) {
#ifdef LAB_DECODER_BATCH
    LumDecodeLane lanes[LUM_DECODE_BATCH_WIDTH];
    int16_t decoded[LUM_DECODE_BATCH_WIDTH][FRAME_SAMPLES];
#ifdef LAB_DECODER_PERSISTENT
    LumDecodeHistory history = {0};
#endif
    int initialized = 0;
    for (; initialized < LUM_DECODE_BATCH_WIDTH; ++initialized) {
        bcg729DecoderChannelContextStruct *context = initBcg729DecoderChannel();
        if (!context) break;
        lanes[initialized] = (LumDecodeLane){context, NULL, decoded[initialized]};
    }
    if (initialized != LUM_DECODE_BATCH_WIDTH) {
        for (int lane = 0; lane < initialized; ++lane) closeBcg729DecoderChannel(lanes[lane].context);
        return 0;
    }
    const int16_t *samples = decoded[0];
#else
    bcg729DecoderChannelContextStruct *codec = initBcg729DecoderChannel();
    if (!codec) return 0;
    int16_t samples[FRAME_SAMPLES];
#endif
    uint8_t frame[1 + PAYLOAD_BYTES], bytes[PCM_BYTES];
    size_t count;
    int ok = 1;
    while ((count = fread(frame, 1, sizeof frame, input)) != 0) {
        if (count != sizeof frame || frame[0] > 1) {
            ok = 0;
            break;
        }
        const uint8_t erased = frame[0];
#ifdef LAB_DECODER_BATCH
        if (erased) {
#ifdef LAB_DECODER_PERSISTENT
            history.valid = 0;
#endif
            for (int lane = 0; lane < LUM_DECODE_BATCH_WIDTH; ++lane)
                bcg729Decoder(lanes[lane].context, NULL, 0, 1, 0, 0, decoded[lane]);
        } else {
            for (int lane = 0; lane < LUM_DECODE_BATCH_WIDTH; ++lane) lanes[lane].payload = frame + 1;
#ifdef LAB_DECODER_PERSISTENT
            lum_decode_active_batch_cached(lanes, LUM_DECODE_BATCH_WIDTH, &history);
#else
            lum_decode_active_batch(lanes, LUM_DECODE_BATCH_WIDTH);
#endif
        }
        /* Replicate the official stream across lanes to exercise the full batch. */
        for (int lane = 1; lane < LUM_DECODE_BATCH_WIDTH; ++lane) {
            if (memcmp(samples, decoded[lane], sizeof decoded[lane]) != 0) ok = 0;
        }
        if (!ok) break;
#else
        bcg729Decoder(codec, erased ? NULL : frame + 1, erased ? 0 : PAYLOAD_BYTES, erased, 0, 0, samples);
#endif
        for (size_t i = 0; i < FRAME_SAMPLES; ++i) {
            const uint16_t value = (uint16_t)samples[i];
            bytes[2 * i] = (uint8_t)value;
            bytes[2 * i + 1] = (uint8_t)(value >> 8);
        }
        if (fwrite(bytes, 1, sizeof bytes, output) != sizeof bytes) {
            ok = 0;
            break;
        }
    }
#ifdef LAB_DECODER_BATCH
    for (int lane = 0; lane < LUM_DECODE_BATCH_WIDTH; ++lane) closeBcg729DecoderChannel(lanes[lane].context);
#else
    closeBcg729DecoderChannel(codec);
#endif
    return ok && !ferror(input);
}

int main(int argc, char **argv) {
    if (argc != 4 || (strcmp(argv[1], "encode") && strcmp(argv[1], "decode"))) {
        fputs("Usage: itu-annex-a encode|decode INPUT OUTPUT\n", stderr);
        return 2;
    }
    FILE *input = fopen(argv[2], "rb");
    if (!input) {
        perror(argv[2]);
        return 1;
    }
    FILE *output = fopen(argv[3], "wb");
    if (!output) {
        perror(argv[3]);
        fclose(input);
        return 1;
    }
    const int encoding = strcmp(argv[1], "encode") == 0;
    int ok = encoding ? encode(input, output) : decode(input, output);
#ifdef LUM_PULSE_BOUNDS_COUNTER
    if (ok && encoding) {
        uint64_t offered, pruned;
        lum_fixed_pulse_bound_counts(&offered, &pruned);
        fprintf(stderr, "pulse_rows_offered=%" PRIu64 " pulse_rows_pruned=%" PRIu64 "\n", offered, pruned);
    }
#endif
#ifdef LUM_PULSE_GRAM_COUNTER
    if (ok && encoding) {
        uint64_t offered, certified;
        lum_fixed_pulse_gram_counts(&offered, &certified);
        fprintf(stderr, "pulse_subframes_offered=%" PRIu64 " pulse_subframes_certified=%" PRIu64 "\n",
                offered, certified);
    }
#endif
#ifdef LUM_PULSE_PASS_COUNTER
    if (ok && encoding) {
        const LumPulsePassCounts counts = lum_fixed_pulse_pass_counts();
        fprintf(stderr, "pulse_passes_offered=%" PRIu64 " pulse_passes_eligible=%" PRIu64
                " pulse_passes_would_skip=%" PRIu64 " pulse_passes_failed_audit=%" PRIu64
                " pulse_passes_eligible_nonwinners=%" PRIu64 "\n",
                counts.offered, counts.eligible, counts.would_skip, counts.failed_audit,
                counts.eligible_nonwinners);
        ok = counts.failed_audit == 0;
    }
#endif
#ifdef LUM_PULSE_SEED_COUNTER
    if (ok && encoding) {
        uint64_t passes, seeded, replays, scalar_candidates;
        lum_fixed_pulse_seed_counts(&passes, &seeded, &replays, &scalar_candidates);
        fprintf(stderr, "pulse_seed_passes=%" PRIu64 " pulse_seed_seeded=%" PRIu64
                " pulse_seed_replays=%" PRIu64 " pulse_seed_scalar_candidates=%" PRIu64 "\n",
                passes, seeded, replays, scalar_candidates);
    }
#endif
    const int output_status = fclose(output);
    fclose(input);
    if (!ok || output_status) fputs("Annex A stream processing failed\n", stderr);
    return ok && !output_status ? 0 : 1;
}
