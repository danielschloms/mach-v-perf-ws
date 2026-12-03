/*
 * Support for the muRISCV-NN suites (nn-kernels, nn-tflm) on Mach-V and on the
 * Vicuna2 Verilator model.
 *
 * Inside the match region (address_match_start .. address_match_end), Mach-V
 * and the RTL must execute the same instruction stream. Program output
 * therefore only goes into a RAM buffer (same code on both sides); nn_flush()
 * writes it out after the region: semihosting (Mach-V) or the UART at 0x400
 * (Vicuna2 testbench).
 */

#ifndef NN_SUPPORT_H
#define NN_SUPPORT_H

#include <stddef.h>

#ifdef __cplusplus
extern "C" {
#endif

void address_match_start(void);
void address_match_end(void);

/* Buffered output (no I/O until nn_flush) */
void nn_putc(int c);
void nn_puts(const char *s);
void nn_printf(const char *fmt, ...) __attribute__((format(printf, 1, 2)));

/* Writes and clears the buffer (per simulator: nn_flush_machv.c / nn_flush_verilator.c) */
void nn_flush(void);

#ifdef __cplusplus
}
#endif

#endif /* NN_SUPPORT_H */
