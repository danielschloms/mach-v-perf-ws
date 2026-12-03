#!/usr/bin/env python3
"""stages.py <target> <first_pc_hex> <count> [--suite embench-iot] [--nop] [--all-stages]

Per-instruction Mach-V stage times and both deltas, from the first execution of
<first_pc_hex> on. Reuses the Mach-V trace if one exists (cmp.py keeps it),
otherwise runs Mach-V. Shows the Vicuna2 stages of interest that the model
has, or all stages of the model with --all-stages. --nop skips addi (nop).
"""
import argparse

from _common import pair_stream, runner

KEEP = ("EX_stg", "V_ID_stg", "V_IQ_stg", "V_DISP_stg", "V1_Unpack_stg", "V1_Pack_stg", "V2_Unpack_stg", "V2_Pack_stg")

ap = argparse.ArgumentParser()
ap.add_argument("target")
ap.add_argument("pc", type=lambda x: int(x, 16))
ap.add_argument("count", type=int)
ap.add_argument("--suite", default="simple-patterns")
ap.add_argument("--nop", action="store_true", help="skip addi lines")
ap.add_argument("--all-stages", action="store_true")
args = ap.parse_args()

cfg = runner.Config(suite=args.suite, keep_traces=True, reuse_machv=True)
stream = pair_stream(cfg, args.target)
if stream is None:
    raise SystemExit(1)
cols = stream.machv.value_columns
show = [(i, c) for i, c in enumerate(cols) if args.all_stages or c in KEEP] or list(enumerate(cols))

n, started = 0, False
for p in stream:
    started = started or p.pc == args.pc
    if not started or (args.nop and p.name == "addi"):
        continue
    print(f"{p.pc:08x} {p.name:12} dE: {p.d_m:4} dV: {p.d_v:4} "
          + " ".join(f"{c.replace('_stg', '')}={p.stages[i]}" for i, c in show))
    n += 1
    if n == args.count:
        break
if not started:
    raise SystemExit(f"PC {args.pc:x} not executed in the match region")
