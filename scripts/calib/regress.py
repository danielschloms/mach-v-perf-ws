#!/usr/bin/env python3
"""regress.py [calib_<name> ...]: Mach-V vs RTL for all regression patterns.

Prints one line per pattern ("<t>  CPI err <x>%  ASD <n>") and the total ASD,
in the format of results/regress_*.txt. The patterns: runner.SIMPLE_PATTERNS_TESTS,
runner.REGRESS_EXTRA_TESTS, every other calib_*.S and the extra arguments.
Verilator runs only for patterns without a trace.
"""
import contextlib
import io
import pathlib
import sys

from _common import paths, runner

src = paths.ROOT / "programs/src/simple-patterns/src"
targets = runner.SIMPLE_PATTERNS_TESTS + runner.REGRESS_EXTRA_TESTS
targets += sorted(p.stem for p in src.glob("calib_*.S"))
targets += [a for a in sys.argv[1:]]
targets = list(dict.fromkeys(targets))

cfg = runner.Config()
runner.ensure_trace_root(cfg.trace_root)
if not runner.ensure_suite_built(cfg, targets, rebuild=False, no_build=False):
    sys.exit(1)

total = 0
for t in targets:
    log = io.StringIO()
    with contextlib.redirect_stdout(log):
        r = runner.compare_target(cfg, t)
    if r is None:
        print(f"{t:26s} FAILED", flush=True)
        continue
    print(f"{t:26s} CPI err {r.cpi_error_pct:+8.3f}%  ASD {r.sum_diff:6d}", flush=True)
    total += r.sum_diff
print(f"{'total ASD':26s} {total}")
