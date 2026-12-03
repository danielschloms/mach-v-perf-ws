#!/usr/bin/env python3
"""Run one program on the Vicuna2 Verilator model, without Mach-V and without a comparison.

    run_verilator.py <t> [--suite <suite>] [options]
    run_verilator.py <path to <t>_verilator or prog_<t>_verilator.txt> [options]

<t> is a target of a suite in programs/build (default suite: simple-patterns;
also embench-iot, nn-kernels, nn-tflm, vicuna2-bugs). The program's UART output
and the testbench result are printed; the exit code is the model's.

Options:
  --vcd FILE           VCD waveform. Uses the model built with TRACE
                       (rtl/vicuna2/build/trace/...), built once with
                       build_verilator.sh --trace if missing.
  --start N, --end N   cycle window of the VCD (default: everything; VCDs grow
                       by MBs per thousand cycles, so give a window for
                       anything but small programs)
  --itrace FILE        text instruction trace ("<pc>, <info>, <cycle>, <delta>")
  --itrace-bin FILE    binary retire trace (doc/trace-format.md); never the
                       stored comparison trace: runner.py owns that one
  --commit PREFIX      register commit logs PREFIX<t>_{x,v}reg_commits_verilator.txt
  --timeout SEC        wall clock limit [default: 3600]

Example (cycle window from: trace.py dump <t> --pc <pc> -n 5):
  scripts/compare/run_verilator.py calib_war --vcd /tmp/war.vcd --start 100 --end 400
  scripts/calib/vcd.py dump /tmp/war.vcd 100 400 issue_valid issue_ready
"""

import argparse
import pathlib
import subprocess
import sys

import paths

# Testbench arguments as in runner.py (Config)
MEM_PORTS, MEM_W, MEM_SZ, MEM_LATENCY, EXTRA_CYCLES = 1, 32, 4194304, 1, 1


def resolve(target: str, suite: str) -> tuple[pathlib.Path, str]:
    """prog_<t>_verilator.txt and the test name <t>_verilator."""
    p = pathlib.Path(target)
    if p.exists():
        p = p.resolve()
        name = p.name
        if name.startswith("prog_") and name.endswith(".txt"):
            return p, name[len("prog_") : -len(".txt")]
        if name.endswith("_verilator"):
            return p.parent / f"prog_{name}.txt", name
        sys.exit(f"error: {p}: expected <t>_verilator or prog_<t>_verilator.txt")
    t = target.removesuffix("_verilator")
    return paths.suite_dir(suite) / f"prog_{t}_verilator.txt", f"{t}_verilator"


def trace_model() -> pathlib.Path:
    m = paths.VERILATOR_MODEL_TRACE
    if not m.exists():
        print(f"--> building the TRACE model ({m.parent}), once", file=sys.stderr)
        log = paths.VERILATOR_TRACE_ROOT / "build.log"
        log.parent.mkdir(parents=True, exist_ok=True)
        with log.open("w") as f:
            rc = subprocess.call(
                [str(paths.ROOT / "scripts/setup/build_verilator.sh"), "--trace",
                 "--build-root", str(paths.VERILATOR_TRACE_ROOT)],
                stdout=f, stderr=subprocess.STDOUT)
        if rc != 0 or not m.exists():
            sys.exit(f"error: TRACE build failed, see {log}")
    return m


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("target")
    ap.add_argument("--suite", default="simple-patterns", choices=sorted(paths.SUITE_DIRS))
    ap.add_argument("--vcd", type=pathlib.Path)
    ap.add_argument("--start", type=int)
    ap.add_argument("--end", type=int)
    ap.add_argument("--itrace", type=pathlib.Path)
    ap.add_argument("--itrace-bin", type=pathlib.Path)
    ap.add_argument("--commit")
    ap.add_argument("--timeout", type=int, default=3600)
    a = ap.parse_args()

    if (a.start is not None or a.end is not None) and a.vcd is None:
        ap.error("--start/--end need --vcd")
    if a.itrace_bin is not None and a.itrace_bin.resolve().is_relative_to(paths.TRACE_ROOT / "rtl"):
        ap.error(f"--itrace-bin: {paths.TRACE_ROOT / 'rtl'} holds the comparison traces (runner.py)")

    prog, name = resolve(a.target, a.suite)
    if not prog.exists():
        sys.exit(f"error: {prog} not found (scripts/setup/build_programs.sh)")
    model = trace_model() if a.vcd else paths.VERILATOR_MODEL
    if not model.exists():
        sys.exit(f"error: {model} not found (scripts/setup/build_verilator.sh)")

    cmd = [str(model), str(prog), str(MEM_PORTS), str(MEM_W), str(MEM_SZ), str(MEM_LATENCY),
           str(EXTRA_CYCLES), name, str(paths.VLEN), "0"]
    if a.vcd:
        a.vcd.parent.mkdir(parents=True, exist_ok=True)
        cmd += ["--trace", str(a.vcd.resolve())]
        if a.start is not None:
            cmd += ["--trace-start", str(a.start)]
        if a.end is not None:
            cmd += ["--trace-end", str(a.end)]
    if a.itrace:
        cmd += ["--itrace", str(a.itrace.resolve())]
    if a.itrace_bin:
        cmd += ["--itrace-bin", str(a.itrace_bin.resolve())]
    if a.commit:
        cmd += ["--commit", a.commit]

    print("-->", " ".join(cmd), file=sys.stderr)
    try:
        rc = subprocess.call(cmd, cwd=prog.parent, timeout=a.timeout)
    except subprocess.TimeoutExpired:
        print(f"error: timeout after {a.timeout} s", file=sys.stderr)
        return 124
    if a.vcd and a.vcd.exists():
        print(f"VCD: {a.vcd} ({a.vcd.stat().st_size / 1e6:.1f} MB)", file=sys.stderr)
    return rc


if __name__ == "__main__":
    sys.exit(main())
