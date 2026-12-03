#!/usr/bin/env python3
"""trace.py: look into compact binary traces (MVTR, doc/trace-format.md).

    trace.py info <file>                         kind, columns, records, bytes per record
    trace.py dump <file> [--pc HEX] [-n N] [--skip N] [--cols A,B,...]
        One line per record: index, PC, the columns (and for the RTL trace the
        retire delta). --pc starts at the first record with that PC.
    trace.py csv <file> > out.csv                the timing trace as ETISS-style CSV
                                                 (stages..., PC), for perf-compare.py

<file> can also be a target name: <name> = rtl/<name>.mvtr under the trace root,
machv:<name> = machv/<name>.mvtr.
"""
import argparse
import pathlib
import sys

import paths
from tracefmt import KIND_RTL, TraceFile


def resolve(arg: str) -> pathlib.Path:
    p = pathlib.Path(arg)
    if p.exists():
        return p
    if arg.startswith("machv:"):
        return paths.machv_trace(arg[6:])
    return paths.rtl_trace(arg)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["info", "dump", "csv"])
    ap.add_argument("file")
    ap.add_argument("--pc", type=lambda x: int(x, 16))
    ap.add_argument("-n", type=int, default=50)
    ap.add_argument("--skip", type=int, default=0)
    ap.add_argument("--cols", help="comma-separated value columns (default: all)")
    args = ap.parse_args()
    tr = TraceFile(resolve(args.file))
    cols = tr.value_columns

    if args.cmd == "info":
        n = sum(1 for _ in tr.records())
        size = tr.path.stat().st_size
        kind = "RTL retire trace" if tr.kind == KIND_RTL else "model timing trace"
        print(f"{tr.path}: {kind}, {n} records, {size} bytes ({size / max(n, 1):.2f} B/record)")
        print("columns:", ", ".join(tr.columns))
        return

    if args.cmd == "csv":
        out = sys.stdout
        out.write(",".join(cols + ["PC"]) + "\n")
        for pc, vals in tr.records():
            out.write(",".join(map(str, vals)) + f",{pc}\n")
        return

    show = range(len(cols))
    if args.cols:
        wanted = [c for c in args.cols.split(",") if c != "PC"]  # the PC is always shown
        unknown = [c for c in wanted if c not in cols]
        if unknown:
            sys.exit(f"unknown columns {unknown}; the trace has: {', '.join(cols)}")
        show = [cols.index(c) for c in wanted]
    started = args.pc is None
    printed, prev_cycle = 0, 0
    for i, (pc, vals) in enumerate(tr.records()):
        delta = vals[0] - prev_cycle if tr.kind == KIND_RTL else None
        prev_cycle = vals[0]
        started = started or pc == args.pc
        if not started or i < args.skip:
            continue
        line = f"{i:10d} {pc:08x} " + " ".join(f"{cols[j]}={vals[j]}" for j in show)
        print(line + (f" delta={delta}" if delta is not None else ""))
        printed += 1
        if printed == args.n:
            break


if __name__ == "__main__":
    main()
