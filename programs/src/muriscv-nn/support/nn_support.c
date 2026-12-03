/*
 * Match labels and the output buffer of the muRISCV-NN suites (nn_support.h).
 * Simulator independent: the same object code on Mach-V and the RTL.
 */

#include "nn_support.h"

#include <errno.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/stat.h>
#include <sys/types.h>

void __attribute__((noinline, section(".common"))) address_match_start(void) {
  volatile int a = 1;
  (void)a;
}
void __attribute__((noinline, section(".common"))) address_match_end(void) {
  volatile int a = 1;
  (void)a;
}

#ifndef NN_OUT_SIZE
#define NN_OUT_SIZE 8192
#endif

/* Read by the per-simulator nn_flush() */
char nn_out[NN_OUT_SIZE + 1];
size_t nn_out_len;
size_t nn_out_dropped;

void nn_putc(int c) {
  if (nn_out_len < NN_OUT_SIZE) {
    nn_out[nn_out_len++] = (char)c;
  } else {
    ++nn_out_dropped;
  }
}

void nn_puts(const char *s) {
  while (*s) {
    nn_putc(*s++);
  }
}

void nn_printf(const char *fmt, ...) {
  char line[256];
  va_list ap;
  va_start(ap, fmt);
  vsnprintf(line, sizeof line, fmt, ap);
  va_end(ap);
  nn_puts(line);
}

/*
 * newlib's stdio (printf in muRISCV-NN's tests) ends up in these. newlib's own
 * stubs are Linux ecalls, which neither Mach-V nor the RTL implements: every
 * descriptor is the output buffer.
 */
ssize_t _write(int fd, const void *buf, size_t n) {
  (void)fd;
  const char *p = (const char *)buf;
  for (size_t i = 0; i < n; ++i) {
    nn_putc(p[i]);
  }
  return (ssize_t)n;
}

int _fstat(int fd, struct stat *st) {
  (void)fd;
  st->st_mode = S_IFCHR;
  return 0;
}

int _isatty(int fd) {
  (void)fd;
  return 1;
}

int _close(int fd) {
  (void)fd;
  return -1;
}

off_t _lseek(int fd, off_t offset, int whence) {
  (void)fd;
  (void)offset;
  (void)whence;
  return -1;
}

ssize_t _read(int fd, void *buf, size_t n) {
  (void)fd;
  (void)buf;
  (void)n;
  return 0;
}

/*
 * Bare-metal heap for malloc (muRISCV-NN's tests allocate their scratch
 * buffers): from _end up to the stack, minus NN_STACK_RESERVE. newlib's own
 * _sbrk is a Linux brk ecall, which neither Mach-V nor the RTL implements.
 * The start is aligned to 64 bytes: _end differs between the Mach-V and the
 * RTL binary (different runtimes), and alignment-dependent paths (memset,
 * memcpy, the kernels' tails) must be the same on both sides.
 */
#ifndef NN_STACK_RESERVE
#define NN_STACK_RESERVE 0x8000
#endif

extern char _end[];
extern char __stack[];

void *_sbrk(ptrdiff_t incr) {
  static char *brk;
  if (!brk) {
    brk = (char *)(((uintptr_t)_end + 63U) & ~(uintptr_t)63U);
  }
  if (incr > (char *)__stack - NN_STACK_RESERVE - brk) {
    errno = ENOMEM;
    return (void *)-1;
  }
  char *const old = brk;
  brk += incr;
  return old;
}
