/*
 * RTL bug: WAR hazard between the multiplier and the load unit.
 *
 *   v8 = 0, v0..v7 = 1, v24..v31 = val (e32, m8, vl = 32)
 *   vmacc.vv v8, v0, v24      -> v8 = val
 *   <write to v6/v7>          (part of the vmacc's v0 source group)
 *
 * h1: vle8.v v6 overwrites v6/v7 before the vmacc has read them, so elements
 * 24..31 are the loaded bytes (packed as e32) times val. h0 (no write),
 * h2 (ALU write to v6) and h3 (load into v2) are correct.
 * Found in muriscv_nn_mat_mul_core_1x_s8 (nn-tflm aww, vww).
 * Returns the number of wrong elements (0 on Mach-V).
 *
 * Expected (Mach-V): All four variants report 0 wrong.
 * RTL: h1 reports 8 wrong ([24..31] = packed src bytes * val).
 */
#include <stdint.h>

#include "nn_support.h"

typedef void fn(const int32_t *, const int8_t *, int32_t *);
fn h0, h1, h2, h3;

static int8_t src[64];
static int32_t val[32], out[32];

static int show(const char *n, fn *f) {
  for (int i = 0; i < 32; i++) {
    out[i] = -1;
  }
  f(val, src, out);
  int bad = 0;
  for (int i = 0; i < 32; i++) {
    bad += out[i] != val[i];
  }
  nn_printf("%s: %d wrong:", n, bad);
  for (int i = 0; i < 32; i++) {
    if (out[i] != val[i]) {
      nn_printf(" [%d]=%ld", i, (long)out[i]);
    }
  }
  nn_printf("\n");
  return bad;
}

int main(void) {
  for (int i = 0; i < 64; i++) {
    src[i] = (int8_t)(i + 1);
  }
  for (int i = 0; i < 32; i++) {
    val[i] = i + 1;
  }
  int bad = show("h0 none     ", h0);
  bad += show("h1 vle8 v6  ", h1);
  bad += show("h2 vmv v6   ", h2);
  bad += show("h3 vle8 v2  ", h3);
  nn_flush();
  return bad;
}
