#include "fixed_wrap.h"

#include <stdio.h>

static int64_t expected_signed32(int64_t value) {
    const int64_t modulus = INT64_C(4294967296);
    int64_t signed32 = value % modulus;
    if (signed32 > INT32_MAX) signed32 -= modulus;
    if (signed32 < INT32_MIN) signed32 += modulus;
    return signed32;
}

int main(void) {
    if (lum_wrap_shift64(INT64_MIN, 1) != 0 || lum_wrap_shift64(INT64_MAX, 1) != -2
        || lum_wrap_shift64(-INT64_C(42138217663303182), 7) != -INT64_C(42138217663303182) * 128)
        return 4;
    const int32_t values[] = {
        INT32_MIN, INT32_MAX, INT16_MIN, INT16_MAX, -4097, -4096, -4095, -1, 0, 1, 4095, 4096, 4097
    };
    const int16_t q12_left[] = {INT16_MIN, -2049, -1, 0, 1, 2049, INT16_MAX};
    const size_t n = sizeof values / sizeof *values;
    for (size_t i = 0; i < n; ++i) {
        if (lum_wrap_shift32(values[i], 14) != expected_signed32((int64_t)values[i] * 16384))
            return 1;
        for (size_t j = 0; j < n; ++j) {
            for (size_t k = 0; k < n; ++k) {
                int64_t product = (int64_t)values[j] * values[k];
                if (lum_wrap_mac32(values[i], values[j], values[k]) != expected_signed32(values[i] + product))
                    return 2;
            }
            for (size_t k = 0; k < sizeof q12_left / sizeof *q12_left; ++k) {
                int64_t product = (int64_t)q12_left[k] * values[j];
                for (unsigned shift = 12; shift <= 14; shift += 2) {
                    const int64_t scale = INT64_C(1) << shift;
                    const int64_t rounded = (product >= 0 ? product : product - (scale - 1)) / scale;
                    if (lum_wrap_mac_q(values[i], q12_left[k], values[j], shift) != expected_signed32(values[i] + rounded))
                        return 3;
                }
            }
        }
    }
    puts("PASS fixed-width wrap and Q12 edge cases");
    return 0;
}
