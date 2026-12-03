#pragma once

#include <stdint.h>

/* Interpret the low 32 bits as a signed two's-complement value without
 * converting an out-of-range unsigned integer to a signed type. */
static inline int32_t lum_signed32(uint32_t bits) {
    if (bits <= INT32_MAX) return (int32_t)bits;
    return -1 - (int32_t)(UINT32_MAX - bits);
}

static inline int32_t lum_wrap_mac32(int32_t sum, int32_t left, int32_t right) {
    return lum_signed32((uint32_t)sum + (uint32_t)left * (uint32_t)right);
}

/* The adaptive and VAD accumulators use Q12 and Q14 respectively. */
static inline int32_t lum_floor_shift32(int32_t value, unsigned shift) {
    const uint32_t biased = (uint32_t)value + UINT32_C(2147483648);
    return (int32_t)(biased >> shift) - (int32_t)(UINT32_C(2147483648) >> shift);
}

static inline int32_t lum_wrap_mac_q(int32_t sum, int16_t left, int32_t right, unsigned shift) {
    const uint32_t mask = (UINT32_C(1) << shift) - 1;
    const int32_t low = (int32_t)((uint32_t)right & mask);
    const int32_t rounded_low = lum_floor_shift32((int32_t)left * low, shift);
    return lum_signed32((uint32_t)sum + (uint32_t)left * (uint32_t)lum_floor_shift32(right, shift)
                        + (uint32_t)rounded_low);
}

static inline int32_t lum_wrap_shift32(int32_t value, unsigned shift) {
    return lum_signed32((uint32_t)value << shift);
}

static inline int64_t lum_wrap_shift64(int64_t value, unsigned shift) {
    const uint64_t bits = (uint64_t)value << shift;
    if (bits <= INT64_MAX) return (int64_t)bits;
    return -1 - (int64_t)(UINT64_MAX - bits);
}
