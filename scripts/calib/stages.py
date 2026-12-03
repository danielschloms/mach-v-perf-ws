#!/usr/bin/env python3
"""stages.py <target> <first_pc_hex> <count> [nop]: per-instruction Mach-V stage times from the match file.

Needs a match file (cmp.py <target> keeps it). "nop": skip addi (nop) lines.
"""
import sys

from _common import paths

t, pc0, cnt = sys.argv[1], int(sys.argv[2], 16), int(sys.argv[3])
KEEP = ("EX_stg", "V_ID_stg", "V_IQ_stg", "V_DISP_stg", "V1_Unpack_stg", "V1_Pack_stg", "V2_Unpack_stg", "V2_Pack_stg")
lines = paths.match_file(t).read_text().splitlines()
start = next((i for i, l in enumerate(lines) if int(l.split("|")[0], 16) == pc0), None)
if start is None:
    raise SystemExit(f"PC {pc0:x} not in {paths.match_file(t)}")
for l in lines[start:start + cnt]:
    f = [x.strip() for x in l.split("|")]
    if f[1] == "addi" and "nop" in sys.argv[4:]:
        continue
    st = {x.split(":")[0]: int(x.split(":")[1]) for x in f[7:] if ":" in x}
    print(f"{f[0]} {f[1]:12} {f[4]:9} {f[5]:9} " + " ".join(f"{k.replace('_stg','')}={st[k]}" for k in KEEP if k in st))
