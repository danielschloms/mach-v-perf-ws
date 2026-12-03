#!/usr/bin/env python3
"""cmp.py <target> [--suite embench-iot] [--all] [--only-diff] [--no-machv] [--jit]

Per instruction: cycles until the next instruction retires (Mach-V cycle-stage
delta vs. RTL retire delta), next to the disassembly. Runs the comparison
(Mach-V, and Verilator only if its trace does not exist yet) and keeps the
Mach-V trace; --no-machv reuses that trace instead of rerunning Mach-V.
"""
import argparse
import contextlib
import io
import re

from _common import ANSI, pair_stream, paths, runner

ap = argparse.ArgumentParser()
ap.add_argument("target")
ap.add_argument("--suite", default="simple-patterns")
ap.add_argument("--all", action="store_true", help="also print scalar instructions")
ap.add_argument("--no-machv", action="store_true", help="reuse the existing Mach-V trace")
ap.add_argument("--jit", action="store_true", help="use the DBT binary instead of the interpreter")
ap.add_argument("--only-diff", action="store_true")
args = ap.parse_args()
t = args.target

cfg = runner.Config(suite=args.suite, keep_traces=True, reuse_machv=args.no_machv)
if args.jit:
    cfg.machv, cfg.machv_args = paths.MACHV_JIT, ("-s", "-t", "1")
runner.ensure_trace_root(cfg.trace_root)
log = io.StringIO()
with contextlib.redirect_stdout(log):
    res = runner.compare_target(cfg, t)
for line in log.getvalue().splitlines():
    if "CPI" in line or "DESYNC" in line or "rror" in line:
        print(ANSI.sub("", line).strip())
if res is None:
    raise SystemExit(1)

asm = {}
for line in open(paths.suite_dir(args.suite) / f"{t}_machv_dump.txt"):
    m = re.match(r"\s*([0-9a-f]+):\s+[0-9a-f]+\s+(.*)", line)
    if m:
        asm[int(m.group(1), 16)] = re.sub(r"\s+", " ", m.group(2).split("#")[0].strip())

cfg.reuse_machv = True
total = 0
prev = None  # (pc, asm) of the previous instruction: its row shows the next deltas
for p in pair_stream(cfg, t):
    if prev is not None:
        pc, a = prev
        total += abs(p.d_m - p.d_v)
        if (args.all or a.startswith("v")) and not (args.only_diff and p.d_m == p.d_v):
            print(f"{pc:08x} {a:40s} E {p.d_m:3d}  R {p.d_v:3d}  {p.d_m - p.d_v:+d}")
    prev = (p.pc, asm.get(p.pc, "?"))
print("sum |diff|:", total)
