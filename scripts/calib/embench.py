#!/usr/bin/env python3
"""embench.py [<benchmark> ...]: Mach-V vs RTL for the Embench benchmarks.

One line per benchmark ("<b>  CPI M <x>  R <y>  err <z>%  ASD <n>"), in the
format of results/embench_*.txt. Default: runner.EMBENCH_IOT_TESTS. Verilator
runs only for benchmarks without a trace (minutes for the large ones).
"""
import contextlib
import io
import sys

from _common import ANSI, paths, runner

cfg = runner.Config(suite="embench-iot")
targets = sys.argv[1:] or runner.EMBENCH_IOT_TESTS
runner.ensure_trace_root(paths.TRACE_ROOT)
if not runner.ensure_suite_built(cfg, targets, rebuild=False, no_build=False):
    sys.exit(1)

for t in targets:
    log = io.StringIO()
    with contextlib.redirect_stdout(log):
        r = runner.compare_target(cfg, t)
    desync = " DESYNC" if "DESYNC" in log.getvalue() else ""
    if r is None:
        print(f"{t:18s} FAILED: " + " / ".join(ANSI.sub("", l) for l in log.getvalue().splitlines() if "rror" in l), flush=True)
        continue
    print(
        f"{t:18s} CPI M {r.cpi_machv:.4f}  R {r.cpi_verilator:.4f}  err {r.cpi_error_pct:+7.3f}%  ASD {r.sum_diff:7d}{desync}",
        flush=True,
    )
