#include "pulse_top2.h"
#include <stdio.h>

static LumPulsePair reference(const int16_t *correlation, int track) {
    LumPulsePair result = {{{0, -1}, {0, -1}}};
    int first = 0;
    for (int search = 0; search < 2; ++search) {
        LumPulse *best = &result.candidates[search];
        for (int j = track; j < 40; j += 5) {
            if (correlation[j] > best->correlation && j != first)
                *best = (LumPulse){j, correlation[j]};
        }
        first = best->index;
    }
    return result;
}

static int check(const int16_t *correlation, int track) {
    const LumPulsePair expected = reference(correlation, track);
    const LumPulsePair actual = lum_pulse_top_two(correlation, track);
    for (int i = 0; i < 2; ++i)
        if (expected.candidates[i].index != actual.candidates[i].index ||
            expected.candidates[i].correlation != actual.candidates[i].correlation)
            return 0;
    return 1;
}

int main(void) {
    const int16_t values[] = {INT16_MIN, -1, 0, INT16_MAX};
    int16_t correlation[40] = {0};
    for (int track = 2; track <= 4; ++track) {
        for (uint32_t pattern = 0; pattern < 65536; ++pattern) {
            for (int slot = 0; slot < 8; ++slot)
                correlation[track + slot * 5] = values[(pattern >> (2 * slot)) & 3];
            if (!check(correlation, track)) {
                fprintf(stderr, "Track %d differs for pattern %lu\n", track, (unsigned long)pattern);
                return 1;
            }
        }
    }
    puts("PASS top two pulses against both original scans on 196608 track patterns");
    return 0;
}
