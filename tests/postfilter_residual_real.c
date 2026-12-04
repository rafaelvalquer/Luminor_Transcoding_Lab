#include "postfilter_residual_real.h"

#include <bcg729/decoder.h>
#include <bcg729/encoder.h>
#include <inttypes.h>
#include <limits.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

int lum_force_residual_scalar;
static size_t frame;
static size_t avx2_calls;
static size_t scalar_calls;
static FILE *fixture;

static int64_t floor_div(int64_t value, int64_t divisor)
{
    return value / divisor - (value % divisor < 0);
}

static void write_samples(const int16_t *samples, int count)
{
    uint8_t bytes[100];
    for (int i = 0; i < count; ++i) {
        const uint16_t bits = (uint16_t)samples[i];
        bytes[2 * i] = (uint8_t)bits;
        bytes[2 * i + 1] = (uint8_t)(bits >> 8);
    }
    if (fwrite(bytes, 2, (size_t)count, fixture) != (size_t)count) {
        perror("Cannot write residual fixture");
        exit(EXIT_FAILURE);
    }
}

void lum_check_postfilter_residual(const int16_t *speech, const int16_t lpc[10],
                                  const int16_t residual[40], const int16_t scaled[40],
                                  int subframe, int used_avx2)
{
    if (used_avx2) ++avx2_calls;
    else ++scalar_calls;

    for (int sample = 0; sample < 40; ++sample) {
        /* The upstream gamma-weighted LPC bounds allow exact, widened arithmetic. */
        int64_t acc = (int64_t)speech[sample] * 4096 + 2048;
        for (int tap = 0; tap < 10; ++tap) {
            acc += (int64_t)lpc[tap] * speech[sample - tap - 1];
            if (acc < INT32_MIN || acc > INT32_MAX) {
                fprintf(stderr, "Residual accumulator exceeds int32 at frame %zu subframe %d sample %d tap %d\n",
                        frame, subframe, sample, tap);
                exit(EXIT_FAILURE);
            }
        }
        int64_t expected = floor_div(acc, 4096);
        if (expected < INT16_MIN) expected = INT16_MIN;
        if (expected > INT16_MAX) expected = INT16_MAX;
        const int64_t expected_scaled = floor_div(expected + 2, 4);
        if (residual[sample] != expected || scaled[sample] != expected_scaled) {
            fprintf(stderr, "%s residual mismatch at frame %zu subframe %d sample %d: "
                    "residual=%d expected=%" PRId64 " scaled=%d expected_scaled=%" PRId64 "\n",
                    used_avx2 ? "AVX2" : "scalar", frame, subframe, sample,
                    residual[sample], expected, scaled[sample], expected_scaled);
            exit(EXIT_FAILURE);
        }
    }
    if (fixture && !lum_force_residual_scalar) {
        write_samples(speech - 10, 50);
        write_samples(lpc, 10);
    }
}

int main(int argc, char **argv)
{
    if (argc > 2) return EXIT_FAILURE;
#ifdef _WIN32
    if (_setmode(_fileno(stdin), _O_BINARY) == -1) {
        perror("Cannot read binary PCM from stdin");
        return EXIT_FAILURE;
    }
#endif
    if (argc == 2 && !(fixture = fopen(argv[1], "wb"))) {
        perror("Cannot open residual fixture");
        return EXIT_FAILURE;
    }
    bcg729EncoderChannelContextStruct *encoder = initBcg729EncoderChannel(1);
    bcg729DecoderChannelContextStruct *runtime = initBcg729DecoderChannel();
    bcg729DecoderChannelContextStruct *fallback = initBcg729DecoderChannel();
    size_t active = 0, sid = 0, no_data = 0, erased = 0;
    uint8_t input[160];
    size_t bytes;
    while ((bytes = fread(input, 1, sizeof(input), stdin)) == sizeof(input)) {
        int16_t pcm[80], output[80], control[80];
        for (int sample = 0; sample < 80; ++sample) {
            const int bits = input[2 * sample] | (input[2 * sample + 1] << 8);
            pcm[sample] = (int16_t)(bits <= INT16_MAX ? bits : bits - 65536);
        }
        uint8_t code[10], length = 0;
        bcg729Encoder(encoder, pcm, code, &length);
        if (length != 0 && length != 2 && length != 10) {
            fprintf(stderr, "Unexpected G.729 frame length %u at frame %zu\n", (unsigned)length, frame);
            return EXIT_FAILURE;
        }
        const int lost = length == 10 && frame % 97 == 31;
        const uint8_t *payload = length && !lost ? code : NULL;
        if (lost) ++erased;
        else if (length == 10) ++active;
        else if (length == 2) ++sid;
        else ++no_data;

        lum_force_residual_scalar = 0;
        bcg729Decoder(runtime, payload, payload ? length : 0, lost, length < 10, 0, output);
        lum_force_residual_scalar = 1;
        bcg729Decoder(fallback, payload, payload ? length : 0, lost, length < 10, 0, control);
        if (memcmp(output, control, sizeof(output)) != 0) {
            fprintf(stderr, "Decoder PCM differs from forced scalar at frame %zu\n", frame);
            return EXIT_FAILURE;
        }
        ++frame;
    }
    closeBcg729DecoderChannel(fallback);
    closeBcg729DecoderChannel(runtime);
    closeBcg729EncoderChannel(encoder);
    if (fixture && fclose(fixture) != 0) {
        perror("Cannot close residual fixture");
        return EXIT_FAILURE;
    }

    if (ferror(stdin) || bytes || !active) {
        fprintf(stderr, "Expected complete PCM frames with active speech\n");
        return EXIT_FAILURE;
    }
    const size_t expected_avx2 = __builtin_cpu_supports("avx2") ? 2 * frame : 0;
    if (avx2_calls != expected_avx2 || scalar_calls != 4 * frame - expected_avx2) {
        fprintf(stderr, "Unexpected dispatch coverage: avx2=%zu scalar=%zu frames=%zu\n",
                avx2_calls, scalar_calls, frame);
        return EXIT_FAILURE;
    }
    printf("%s frames=%zu active=%zu sid=%zu no_data=%zu erased=%zu avx2_subframes=%zu scalar_subframes=%zu\n",
           avx2_calls ? "PASS" : "SKIP_AVX2_SCALAR_PASS", frame, active, sid, no_data, erased,
           avx2_calls, scalar_calls);
    return avx2_calls ? EXIT_SUCCESS : 77;
}
