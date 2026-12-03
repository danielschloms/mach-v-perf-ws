/*
 * mask_logical.c in the kernel: muriscv_nn_avgpool_s8 with the shape of
 * nn-tflm ic's pooling layer (8x8x64 -> 1x1x64) against a scalar reference.
 * Returns the number of wrong channels.
 *
 * Expected (Mach-V): 0 of 64 wrong.
 * RTL: c61: -2 ref -3, 1 of 64 wrong.
 */
#include <stdint.h>

#include "muriscv_nn_functions.h"
#include "nn_support.h"

#define C 64
static int8_t in[8 * 8 * C], out[C + 32];

int main(void) {
  uint32_t x = 777;
  for (int i = 0; i < 8 * 8 * C; i++) {
    x = x * 1103515245U + 12345U;
    in[i] = (int8_t)(x >> 16);
  }
  muriscv_nn_context ctx = {0, 0};
  muriscv_nn_pool_params p = {{8, 8}, {0, 0}, {-128, 127}};
  muriscv_nn_dims id = {1, 8, 8, C}, fd = {1, 8, 8, 1}, od = {1, 1, 1, C};
  muriscv_nn_avgpool_s8(&ctx, &p, &id, in, &fd, &od, out);
  int bad = 0;
  for (int c = 0; c < C; c++) {
    int32_t s = 0;
    for (int i = 0; i < 64; i++) {
      s += in[i * C + c];
    }
    s = s > 0 ? (s + 32) / 64 : (s - 32) / 64;
    if (s != out[c]) {
      if (bad < 8) {
        nn_printf("c%d: %d ref %ld\n", c, out[c], (long)s);
      }
      bad++;
    }
  }
  nn_printf("%d of %d wrong\n", bad, C);
  nn_flush();
  return bad;
}
