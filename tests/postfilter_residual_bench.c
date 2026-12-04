#if !defined(_WIN32)
#define _POSIX_C_SOURCE 200809L
#endif

#include "postfilter_residual_avx2.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#ifdef _WIN32
#include <windows.h>
#else
#include <time.h>
#endif

typedef struct {
    int16_t speech[50];
    int16_t lpc[10];
} ResidualInput;

static double cpu_seconds(void)
{
#ifdef _WIN32
    FILETIME created, exited, kernel, user;
    if (!GetProcessTimes(GetCurrentProcess(), &created, &exited, &kernel, &user)) exit(EXIT_FAILURE);
    const uint64_t kernel_ticks = ((uint64_t)kernel.dwHighDateTime << 32) | kernel.dwLowDateTime;
    const uint64_t user_ticks = ((uint64_t)user.dwHighDateTime << 32) | user.dwLowDateTime;
    return (kernel_ticks + user_ticks) * 1e-7;
#else
    struct timespec elapsed;
    if (clock_gettime(CLOCK_PROCESS_CPUTIME_ID, &elapsed) != 0) exit(EXIT_FAILURE);
    return elapsed.tv_sec + elapsed.tv_nsec * 1e-9;
#endif
}

static void scalar(const int16_t *speech, const int16_t *lpc, int16_t *residual, int16_t *scaled)
{
    for (int i = 0; i < 40; ++i) {
        // Fixture coefficients satisfy the upstream Gamma_N bound.
        int32_t acc = 4096 * (int32_t)speech[i];
        for (int tap = 0; tap < 10; ++tap) acc += (int32_t)lpc[tap] * speech[i - 1 - tap];
        int32_t value = (acc + 2048) >> 12;
        if (value > INT16_MAX) value = INT16_MAX;
        if (value < INT16_MIN) value = INT16_MIN;
        residual[i] = (int16_t)value;
        scaled[i] = (int16_t)((value + 2) >> 2);
    }
}

int main(int argc, char **argv)
{
    typedef void (*Kernel)(const int16_t *, const int16_t *, int16_t *, int16_t *);
    if (argc != 4 || (strcmp(argv[1], "scalar") != 0 && strcmp(argv[1], "avx2") != 0)) {
        fputs("Usage: postfilter-residual-bench scalar|avx2 FIXTURE PASSES\n", stderr);
        return EXIT_FAILURE;
    }
    if (!__builtin_cpu_supports("avx2")) {
        fputs("AVX2 unavailable\n", stderr);
        return EXIT_FAILURE;
    }
    char *end;
    const unsigned long passes = strtoul(argv[3], &end, 10);
    if (*end || !passes || passes > 1000000) return EXIT_FAILURE;

    _Static_assert(sizeof(ResidualInput) == 120, "invalid little-endian fixture layout");
    FILE *fixture = fopen(argv[2], "rb");
    if (!fixture || fseek(fixture, 0, SEEK_END) != 0) return EXIT_FAILURE;
    const long bytes = ftell(fixture);
    if (bytes <= 0 || bytes % sizeof(ResidualInput) || fseek(fixture, 0, SEEK_SET) != 0) return EXIT_FAILURE;
    const size_t rows = (size_t)bytes / sizeof(ResidualInput);
    ResidualInput *inputs = malloc((size_t)bytes);
    if (!inputs || fread(inputs, sizeof(*inputs), rows, fixture) != rows) return EXIT_FAILURE;
    fclose(fixture);

    for (size_t row = 0; row < rows; ++row) {
        int norm = 0;
        for (int tap = 0; tap < 10; ++tap) norm += abs((int)inputs[row].lpc[tap]);
        if (norm > 39947) {
            fprintf(stderr, "Gamma_N bound exceeded at subframe %zu\n", row);
            return EXIT_FAILURE;
        }
        int16_t scalar_residual[40], scalar_scaled[40], avx2_residual[40], avx2_scaled[40];
        scalar(inputs[row].speech + 10, inputs[row].lpc, scalar_residual, scalar_scaled);
        lum_postfilter_residual_avx2(inputs[row].speech + 10, inputs[row].lpc, avx2_residual, avx2_scaled);
        if (memcmp(scalar_residual, avx2_residual, sizeof(scalar_residual)) ||
            memcmp(scalar_scaled, avx2_scaled, sizeof(scalar_scaled))) {
            fprintf(stderr, "Fixture mismatch at subframe %zu\n", row);
            return EXIT_FAILURE;
        }
    }

    const Kernel kernel = strcmp(argv[1], "avx2") == 0 ? lum_postfilter_residual_avx2 : scalar;
    uint64_t checksum = 0;
    int16_t residual[40], scaled[40];
    const double start = cpu_seconds();
    for (unsigned long pass = 0; pass < passes; ++pass) {
        const size_t sample = pass % 40;
        for (size_t row = 0; row < rows; ++row) {
            kernel(inputs[row].speech + 10, inputs[row].lpc, residual, scaled);
            checksum += (uint16_t)residual[sample] + (uint16_t)scaled[sample];
        }
    }
    const double elapsed = cpu_seconds() - start;
    printf("{\"kernel\":\"%s\",\"rows\":%zu,\"passes\":%lu,\"cpu_seconds\":%.9f,"
           "\"cpu_ns_per_subframe\":%.6f,\"checksum\":%llu}\n",
           argv[1], rows, passes, elapsed, elapsed * 1e9 / ((double)rows * passes),
           (unsigned long long)checksum);
    free(inputs);
    return EXIT_SUCCESS;
}
