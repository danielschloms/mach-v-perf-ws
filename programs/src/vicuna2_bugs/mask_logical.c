/*
 * RTL bug: the mask-logical instructions write only vl - 4 mask bits.
 *
 *   v0 = 0; <op> at e32/m8; vs1r.v v0
 *
 * vmset.m (vmxnor.mm) and vmnot.m (vmnand.mm) set bits 0..vl-5 only; the
 * compare vmsgt.vi sets all vl bits. The same at e8/m1, e8/m2, e16/m2 and
 * e32/m1 (vl <= 4: no bit). Returns the number of wrong masks.
 *
 * Expected (Mach-V): vl1=00000001 vl6=0000003f ... vl31=7fffffff for all three instructions.
 * RTL: vmset and vmnot print vl1=00000000 vl6=00000003 ... vl31=07ffffff.
 */
#include <stdint.h>

#include "nn_support.h"

typedef void fn(int, uint8_t *);
fn n0, n1, n2;

static uint8_t m[16];

static int run(const char *n, fn *f) {
  int bad = 0;
  nn_printf("%s:", n);
  for (int vl = 1; vl <= 32; vl += 5) {
    f(vl, m);
    uint32_t const bits = m[0] | (uint32_t)m[1] << 8 | (uint32_t)m[2] << 16 | (uint32_t)m[3] << 24;
    uint32_t const want = vl == 32 ? 0xffffffffU : (1U << vl) - 1U;
    bad += bits != want;
    nn_printf(" vl%d=%08lx", vl, (unsigned long)bits);
  }
  nn_printf("\n");
  return bad;
}

int main(void) {
  int bad = run("vmset", n0);
  bad += run("vmnot", n1);
  bad += run("vmsgt", n2);
  nn_flush();
  return bad;
}
