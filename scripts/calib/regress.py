#!/usr/bin/env python3
"""regress.py [calib_<name> ...]: Mach-V vs RTL for all regression patterns.

Prints one line per pattern ("<t>  CPI err <x>%  ASD <n>") and the total ASD,
in the format of results/regress_*.txt. The patterns: runner.SIMPLE_PATTERNS_TESTS,
runner.REGRESS_EXTRA_TESTS, every other calib_*.S, the extra arguments, and
then the Embench benchmarks in runner.REGRESS_EMBENCH_TESTS (edn).
Verilator runs only for patterns without a trace.
"""
import contextlib
import io
import sys

from _common import paths, runner

src = paths.ROOT / "programs/src/simple-patterns/src"
targets = runner.SIMPLE_PATTERNS_TESTS + runner.REGRESS_EXTRA_TESTS
targets += sorted(p.stem for p in src.glob("calib_*.S"))
targets += [a for a in sys.argv[1:]]
targets = [(t, "simple-patterns") for t in dict.fromkeys(targets)]
targets += [(t, "embench-iot") for t in runner.REGRESS_EMBENCH_TESTS]

cfgs = {suite: runner.Config(suite=suite) for suite in ("simple-patterns", "embench-iot")}
runner.ensure_trace_root(paths.TRACE_ROOT)
for suite, cfg in cfgs.items():
    if not runner.ensure_suite_built(cfg, [t for t, s in targets if s == suite], rebuild=False, no_build=False):
        sys.exit(1)

total = 0
for t, suite in targets:
    cfg = cfgs[suite]
    log = io.StringIO()
    with contextlib.redirect_stdout(log):
        r = runner.compare_target(cfg, t)
    if r is None:
        print(f"{t:26s} FAILED", flush=True)
        continue
    print(f"{t:26s} CPI err {r.cpi_error_pct:+8.3f}%  ASD {r.sum_diff:6d}", flush=True)
    total += r.sum_diff
print(f"{'total ASD':26s} {total}")
