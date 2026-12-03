// Compact binary retire trace (MVTR kind 0), the format of Mach-V's binary
// timing trace (doc/trace-format.md in the mach-v-perf workspace):
//   "MVTR" | u8 version 1 | u8 kind 0 | u8 n_cols 2 | "PC" | "cycle" | record*
//   record := zz(pc - prev_pc) | uvar(mask) | [zz(cycle - prev_cycle) if mask & 1]
// uvar: LEB128; zz: ZigZag.

#pragma once

#include <cstdint>
#include <cstdio>

class RetireTraceWriter {
public:
  explicit RetireTraceWriter(FILE *f) : f_(f) {
    static const unsigned char head[] = {'M', 'V', 'T', 'R', 1, 0, 2,
                                         2, 'P', 'C', 5, 'c', 'y', 'c', 'l', 'e'};
    fwrite(head, 1, sizeof head, f_);
  }

  void record(uint32_t pc, uint64_t cycle) {
    unsigned char buf[32], *out = buf;
    out = uvar(out, zz(int64_t(pc) - int64_t(prev_pc_)));
    bool changed = cycle != prev_cycle_;
    *out++ = changed ? 1 : 0;
    if (changed)
      out = uvar(out, zz(int64_t(cycle - prev_cycle_)));
    fwrite(buf, 1, size_t(out - buf), f_);
    prev_pc_ = pc;
    prev_cycle_ = cycle;
  }

private:
  static uint64_t zz(int64_t v) { return (uint64_t(v) << 1) ^ uint64_t(v >> 63); }
  static unsigned char *uvar(unsigned char *out, uint64_t v) {
    for (; v >= 0x80; v >>= 7)
      *out++ = (unsigned char)(v | 0x80);
    *out++ = (unsigned char)v;
    return out;
  }

  FILE *f_;
  uint32_t prev_pc_ = 0;
  uint64_t prev_cycle_ = 0;
};
