/*
 * Board support package for embench-iot (Mach-V and the Vicuna2 Verilator model).
 *
 * embench-iot (support/main.c) calls initialise_board(), start_trigger(),
 * stop_trigger() and warm_caches() (the latter is provided per-benchmark).
 * start_trigger() / stop_trigger() bracket the timed region with calls to
 * address_match_start() / address_match_end(): the comparison
 * (scripts/compare) only matches the instructions between these labels.
 * Program exit is the runtime's: semihosting (Mach-V) or the 0x408 signal (RTL).
 */

#include <stdint.h>

void __attribute__((noinline, section(".common"))) address_match_start() {
  volatile int a = 1;
}
void __attribute__((noinline, section(".common"))) address_match_end() {
  volatile int a = 1;
}

void initialise_board(void) {}

void __attribute__((noinline, externally_visible)) start_trigger(void) {
  address_match_start();
}

void __attribute__((noinline, externally_visible)) stop_trigger(void) {
  address_match_end();
}
