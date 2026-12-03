#include <bcg729/decoder.h>
#include <bcg729/encoder.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>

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
    bcg729DecoderChannelContextStruct *codec = initBcg729DecoderChannel();
    if (!codec) return 0;
    uint8_t frame[1 + PAYLOAD_BYTES], bytes[PCM_BYTES];
    int16_t samples[FRAME_SAMPLES];
    size_t count;
    int ok = 1;
    while ((count = fread(frame, 1, sizeof frame, input)) != 0) {
        if (count != sizeof frame || frame[0] > 1) {
            ok = 0;
            break;
        }
        const uint8_t erased = frame[0];
        bcg729Decoder(codec, erased ? NULL : frame + 1, erased ? 0 : PAYLOAD_BYTES, erased, 0, 0, samples);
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
    closeBcg729DecoderChannel(codec);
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
    const int ok = strcmp(argv[1], "encode") == 0 ? encode(input, output) : decode(input, output);
    const int output_status = fclose(output);
    fclose(input);
    if (!ok || output_status) fputs("Annex A stream processing failed\n", stderr);
    return ok && !output_status ? 0 : 1;
}
