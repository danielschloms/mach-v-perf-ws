/*
 * RTL bug (mask_logical.c) in its original context: the rounding, division,
 * clamp and narrowing of muriscv_nn_avgpool_s8 (nn-tflm ic), verbatim, for
 * random sums and every vl 1..32. The rounding (vmsgt, masked vadd, vmnot.m,
 * masked vsub) is skipped for the elements vmnot.m does not cover.
 * Returns the number of wrong elements.
 *
 * Expected (Mach-V): 0 wrong elements in 128 runs.
 * RTL: 249 wrong elements in 128 runs (always among the last 4 of a vector).
 */
#include <stdint.h>

#include "nn_support.h"

void tail(int32_t *sums, int vl, int count, int8_t *out);

static int32_t s[32], keep[32];
static int8_t o[32];

int main(void) {
  uint32_t x = 99;
  int bad = 0, runs = 0;
  for (int rep = 0; rep < 4; rep++) {
    for (int vl = 1; vl <= 32; vl++) {
      for (int i = 0; i < vl; i++) {
        x = x * 1103515245U + 12345U;
        s[i] = keep[i] = (int32_t)((x >> 16) % 2001) - 1000;
      }
      tail(s, vl, 64, o);
      runs++;
      for (int i = 0; i < vl; i++) {
        int32_t const r = keep[i] > 0 ? (keep[i] + 32) / 64 : (keep[i] - 32) / 64;
        if (r != o[i]) {
          if (bad < 10) {
            nn_printf("vl %d [%d]: sum %ld -> %d, ref %ld\n", vl, i, (long)keep[i], o[i], (long)r);
          }
          bad++;
        }
      }
    }
  }
  nn_printf("%d wrong elements in %d runs\n", bad, runs);
  nn_flush();
  return bad;
}
