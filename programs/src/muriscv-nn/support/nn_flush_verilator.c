/* nn_flush() for the Vicuna2 testbench: bytes written to 0x400 go to stderr */

#include "nn_support.h"

#include <stdint.h>

#define UART_DATA ((volatile uint32_t *)0x400)

extern char nn_out[];
extern size_t nn_out_len;
extern size_t nn_out_dropped;

static void uart_write0(const char *s) {
  while (*s) {
    *UART_DATA = (uint32_t)(unsigned char)*s++;
  }
}

void nn_flush(void) {
  nn_out[nn_out_len] = '\0';
  uart_write0(nn_out);
  if (nn_out_dropped) {
    uart_write0("\n[nn_support: output buffer full, output truncated]\n");
  }
  nn_out_len = nn_out_dropped = 0;
}
