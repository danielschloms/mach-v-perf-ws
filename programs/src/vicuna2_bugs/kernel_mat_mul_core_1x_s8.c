/*
 * war_vmacc_vle.c in the kernel: muriscv_nn_mat_mul_core_1x_s8 (64 elements,
 * 4 columns) against a scalar reference. On the RTL, sum (the column sum,
 * accumulated by vmacc.vv v8,v0,v24) is wrong; acc is right.
 * Returns the number of wrong columns.
 *
 * Expected (Mach-V): c0..c3 ok.
 * RTL: all four BAD: acc right, sum huge (e.g. -94518900 instead of 142).
 */
#include <stdint.h>

#include "muriscv_nn_support_functions.h"
#include "nn_support.h"

static int8_t row[64], col[64 * 4];

int main(void) {
  uint32_t x = 12345;
  for (int i = 0; i < 64; i++) {
    x = x * 1103515245U + 12345U;
    row[i] = (int8_t)(x >> 16);
  }
  for (int i = 0; i < 256; i++) {
    x = x * 1103515245U + 12345U;
    col[i] = (int8_t)(x >> 16);
  }
  int bad = 0;
  for (int c = 0; c < 4; c++) {
    int32_t sum = 0, acc = 0, rs = 0, ra = 0;
    muriscv_nn_mat_mul_core_1x_s8(64, row, col + 64 * c, &sum, &acc);
    for (int i = 0; i < 64; i++) {
      rs += col[64 * c + i];
      ra += row[i] * col[64 * c + i];
    }
    int const ok = sum == rs && acc == ra;
    bad += !ok;
    nn_printf("c%d: sum %ld acc %ld | ref %ld %ld %s\n", c, (long)sum, (long)acc, (long)rs, (long)ra, ok ? "ok" : "BAD");
  }
  nn_flush();
  return bad;
}
