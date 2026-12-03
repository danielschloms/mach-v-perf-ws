#!/usr/bin/env python3
"""cmp.py <target> [--all] [--only-diff] [--no-machv] [--jit]

Per instruction: cycles until the next instruction retires (Mach-V EX_stg delta
vs. RTL retire delta), next to the disassembly. Runs the comparison (Mach-V, and
Verilator only if its trace does not exist yet) and keeps the match file;
--no-machv only re-reads the existing match file.
"""
import argparse
import re

from _common import ANSI, paths, runner

ap = argparse.ArgumentParser()
ap.add_argument("target")
ap.add_argument("--suite", default="simple-patterns")
ap.add_argument("--all", action="store_true", help="also print scalar instructions")
ap.add_argument("--no-machv", action="store_true", help="don't rerun; use the existing match file")
ap.add_argument("--jit", action="store_true", help="use the DBT binary instead of the interpreter")
ap.add_argument("--only-diff", action="store_true")
args = ap.parse_args()
t = args.target

cfg = runner.Config(suite=args.suite, keep_traces=True)
if args.jit:
    cfg.machv, cfg.machv_args = paths.MACHV_JIT, ("-s", "-t", "1")
if not args.no_machv:
    runner.ensure_trace_root(cfg.trace_root)
    import contextlib, io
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

rows = []
for line in open(paths.match_file(t)):
    f = [x.strip() for x in line.split("|")]
    if len(f) > 6 and f[4].startswith("dE"):
        rows.append((int(f[0], 16), int(f[4].split(":")[1]), int(f[5].split(":")[1])))

total = 0
for i, (pc, _, _) in enumerate(rows[:-1]):
    a = asm.get(pc, "?")
    de, dv = rows[i + 1][1], rows[i + 1][2]
    total += abs(de - dv)
    if not args.all and not a.startswith("v"):
        continue
    if args.only_diff and de == dv:
        continue
    print(f"{pc:08x} {a:40s} E {de:3d}  R {dv:3d}  {de - dv:+d}")
print("sum |diff|:", total)
