/*
 * RTL bug: a mask store vsm.v aborts the RTL with the assertion
 * fifo_v3 empty_read (pulp_common_cells/src/fifo_v3.sv), the same assertion as
 * TFLM's auto-vectorized strided stores. Without the vsm.v the sequence
 * (vmsgt, masked vadd) is correct. Returns the number of wrong elements.
 *
 * Expected (Mach-V): vsm_assert: 0 of 528 wrong.
 * RTL: %Error ... fifo_v3.sv:149: Verilog $stop, no output.
 */
#include <stdint.h>

#include "nn_support.h"

void vsm_assert(int32_t *, int, int, int32_t *);

static int32_t s[32], keep[32], scratch[64];

int main(void) {
  uint32_t x = 5;
  int bad = 0, tot = 0;
  for (int vl = 1; vl <= 32; vl++) {
    for (int i = 0; i < vl; i++) {
      x = x * 1103515245U + 12345U;
      s[i] = keep[i] = (int32_t)((x >> 16) % 2001) - 1000;
    }
    vsm_assert(s, vl, 32, scratch);
    for (int i = 0; i < vl; i++, tot++) {
      bad += (keep[i] > 0 ? keep[i] + 32 : keep[i]) != s[i];
    }
  }
  nn_printf("vsm_assert: %d of %d wrong\n", bad, tot);
  nn_flush();
  return bad;
}
