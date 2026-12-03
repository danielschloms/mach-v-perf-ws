/*
 * nn_flush() for Mach-V: semihosting SYS_OPEN(":tt", "w") + SYS_WRITE.
 * (Not SYS_WRITE0/SYS_WRITEC: Mach-V reads their a1 as a parameter block, the
 * spec passes the string/character address directly.)
 */

#include "nn_support.h"

#include <stdint.h>
#include <string.h>

#define SYS_OPEN 0x01
#define SYS_WRITE 0x05
#define MODE_W 4 /* ":tt" opened for writing = stdout */

extern char nn_out[];
extern size_t nn_out_len;
extern size_t nn_out_dropped;

static intptr_t sh_call(intptr_t op, void *param) {
  register intptr_t a1 asm("a1") = (intptr_t)param;
  register intptr_t a0 asm("a0") = op;
  asm volatile(".balign 16             \n"
               ".option push           \n"
               ".option norvc          \n"
               "slli zero, zero, 0x1f  \n"
               "ebreak                 \n"
               "srai zero, zero, 0x7   \n"
               ".option pop            \n"
               : "+r"(a0)
               : "r"(a1)
               : "memory");
  return a0;
}

static void sh_write(const char *s, size_t n) {
  static intptr_t fd = -1;
  if (fd < 0) {
    static char tt[] = ":tt";
    intptr_t open_args[3] = {(intptr_t)tt, MODE_W, 3};
    fd = sh_call(SYS_OPEN, open_args);
  }
  intptr_t write_args[3] = {fd, (intptr_t)s, (intptr_t)n};
  sh_call(SYS_WRITE, write_args);
}

void nn_flush(void) {
  static const char trunc[] = "\n[nn_support: output buffer full, output truncated]\n";
  sh_write(nn_out, nn_out_len);
  if (nn_out_dropped) {
    sh_write(trunc, sizeof trunc - 1);
  }
  nn_out_len = nn_out_dropped = 0;
}
