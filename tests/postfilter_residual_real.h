#ifndef LUMINOR_POSTFILTER_RESIDUAL_REAL_H
#define LUMINOR_POSTFILTER_RESIDUAL_REAL_H

#include <stdint.h>

/* Only linked by the single-threaded real-input validation harness. */
extern int lum_force_residual_scalar;
void lum_check_postfilter_residual(const int16_t *speech, const int16_t lpc[10],
                                  const int16_t residual[40], const int16_t scaled[40],
                                  int subframe, int used_avx2);

#endif
