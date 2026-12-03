#!/usr/bin/env python3
"""Mach-V vs Verilator RTL comparison, one target at a time, traces in tmpfs.

For each target:
  1. run Mach-V (Vicuna2 model, timing trace via MACHV_PERF_TRACE) on <t>_machv,
  2. run the Verilator model on <t>_verilator, only if its itrace does not exist
     yet (or with --rerun-verilator): the RTL is deterministic, so the trace is
     reused across model iterations,
  3. compare per instruction (fastcomparison) and print CPI error, ASD and the
     vector instruction statistics per unit.

Traces go to --trace-root (default: paths.TRACE_ROOT, a tmpfs), see paths.py.

Usage:
    runner.py                                      # all simple patterns
    runner.py --suite embench-iot [-t edn]         # Embench (default: EMBENCH_IOT_TESTS)
    runner.py --suite nn-kernels [-t convolve_s8]  # muRISCV-NN kernel unit tests
    runner.py --suite nn-tflm [-t aww]             # int8 networks on TFLM + muRISCV-NN
    runner.py -t crit_toy -t load_store --keep-traces
    runner.py --jit -t crit_toy                    # Mach-V DBT instead of the interpreter
    runner.py --dry-run

Each run also writes a Markdown report to out/<suite>_<timestamp>.md (report.py).
"""

import argparse
import os
import pathlib
import shutil
import subprocess
import sys
from dataclasses import dataclass

import fastcomparison
import paths
import report
import tracefmt
from util import check_path, error, info, success, warn

# The itrace of the Vicuna2 testbench has PCs with bit 31 set relative to the
# objdump addresses (same default as in perf-est-v2).
VERILATOR_ADDR_OFFSET = int(os.environ.get("VERILATOR_ADDR_OFFSET", "0x80000000"), 0)

# Pure-ASM vector patterns compared by default. load_div_vv_store /
# load_div_vx_store are excluded: the RTL deadlocks on vdiv.vv.
SIMPLE_PATTERNS_TESTS = [
    "crit_toy",
    "load_alu_vv_store",
    "load_alu_vx_store",
    "load_macc_vv_store",
    "load_mul_vv_store",
    "load_red_store",
    "load_store",
    "loadstores",
    "store_unpack_interleave",
    "vmv_red_vmv",
    "vmv_v_i_store",
    "vmv_x_s_store",
    "vmacc_inplace_ilp",
    "vsext_fanout_ilp",
    "branch",
    "load_pair_store",
    "load_vmvnr_store",
    "load_seg_unit",
    "load_stride_store",
    "load_idx_store",
    "load_mask_elemwise",
    "load_sld_store",
    "load_gather_store",
]

# Embench-IoT benchmarks compared by default. statemate is excluded (as in
# perf-est-v2).
EMBENCH_IOT_TESTS = [
    "aha-mont64",
    "crc32",
    "depthconv",
    "edn",
    "huffbench",
    "matmult-int",
    "md5sum",
    "nettle-aes",
    "nettle-sha256",
    "nsichneu",
    "picojpeg",
    "qrduino",
    "sglib-combined",
    "slre",
    "tarfind",
    "ud",
    "wikisort",
    "xgboost",
]

# Embench benchmarks in the regression (after the patterns)
REGRESS_EMBENCH_TESTS = ["edn"]

# muRISCV-NN kernel unit tests (programs/src/muriscv-nn/kernels): upstream's
# test list, one program per kernel, all its test cases in the match region.
NN_KERNELS_TESTS = [
    "avgpool_s8",
    "avgpool_s16",
    "convolve_s8",
    "convolve_s16",
    "depthwise_conv_3x3_s8",
    "depthwise_conv_fast_s16",
    "depthwise_conv_s8",
    "depthwise_conv_s8_opt",
    "depthwise_conv_s16",
    "elementwise_add_s8",
    "elementwise_add_s16",
    "elementwise_mul_s8",
    "elementwise_mul_s16",
    "fully_connected_s8",
    "fully_connected_s16",
    "maxpool_s8",
    "maxpool_s16",
    "relu_q7",
    "relu6_s8",
    "softmax_s8",
    "softmax_s8_s16",
    "softmax_s16",
    "svdf_s8",
    "svdf_state_s16_s8",
    "lstm_unidirectional_s8",
    "lstm_unidirectional_s16",
]

# int8 networks on TFLM + muRISCV-NN (programs/src/muriscv-nn/tflm), one
# inference in the match region; ordered by size.
NN_TFLM_TESTS = ["toy", "aww", "ic", "vww"]

DEFAULT_TARGETS = {
    "simple-patterns": SIMPLE_PATTERNS_TESTS,
    "embench-iot": EMBENCH_IOT_TESTS,
    "nn-kernels": NN_KERNELS_TESTS,
    "nn-tflm": NN_TFLM_TESTS,
}

# Additional patterns of the regression (scripts/calib/regress.py), in the order
# of the ETISS-era results; regress.py appends calib_* patterns not listed here.
REGRESS_EXTRA_TESTS = [
    "load_store_misaligned",
    "calib_widening",
    "calib_v2dep",
    "calib_deplat",
    "calib_chain",
    "calib_fir",
    "calib_red1",
    "calib_red2",
    "calib_red3",
    "calib_red4",
    "calib_red5",
    "calib_red6",
    "calib_frac",
    "calib_war",
    "calib_edn",
    "calib_xdep",
]


@dataclass
class Config:
    suite: str = "simple-patterns"
    trace_root: pathlib.Path = paths.TRACE_ROOT
    machv: pathlib.Path = paths.MACHV_INTERP
    machv_args: tuple[str, ...] = ()
    keep_traces: bool = False
    dry_run: bool = False
    rerun_verilator: bool = False
    reuse_machv: bool = False  # keep an existing Mach-V trace instead of rerunning
    mem_ports: int = 1
    mem_w: int = 32
    mem_sz: int = 4194304
    mem_latency: int = 1
    extra_cycles: int = 1
    verilator_timeout: int = 900  # seconds; nn-tflm ic/vww take ~7 min

    @property
    def suite_dir(self) -> pathlib.Path:
        return paths.suite_dir(self.suite)


@dataclass
class TargetFiles:
    machv_elf: pathlib.Path
    machv_dump: pathlib.Path
    verilator_dump: pathlib.Path
    verilator_prog: pathlib.Path
    machv_trace: pathlib.Path
    rtl_trace: pathlib.Path
    diff: pathlib.Path

    @classmethod
    def of(cls, cfg: Config, target: str) -> "TargetFiles":
        d, root = cfg.suite_dir, cfg.trace_root
        return cls(
            machv_elf=d / f"{target}_machv",
            machv_dump=d / f"{target}_machv_dump.txt",
            verilator_dump=d / f"{target}_verilator_dump.txt",
            verilator_prog=d / f"prog_{target}_verilator.txt",
            machv_trace=paths.machv_trace(target, root),
            rtl_trace=paths.rtl_trace(target, root),
            diff=paths.diff_file(target, root),
        )


def fs_type(path: pathlib.Path) -> str:
    try:
        return subprocess.run(
            ["stat", "-f", "-c", "%T", str(path)], capture_output=True, text=True, check=True
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return "?"


def ensure_trace_root(trace_root: pathlib.Path) -> None:
    try:
        trace_root.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        error("ensure_trace_root", f"Cannot create {trace_root}: {exc}")
        sys.exit(1)
    ftype = fs_type(trace_root)
    if ftype != "tmpfs":
        error(
            "ensure_trace_root",
            f"{trace_root} is on a '{ftype}' filesystem, not tmpfs; traces would hit the disk. "
            "Mount one: sudo mount -t tmpfs -o size=64G tmpfs /mnt/traces_ram",
        )
        sys.exit(1)


# --------------------------------------------------------------------------
# Simulator commands
# --------------------------------------------------------------------------
def machv_cmd(cfg: Config, f: TargetFiles) -> list[str]:
    return [str(cfg.machv), *cfg.machv_args, str(f.machv_elf)]


def verilator_cmd(cfg: Config, f: TargetFiles, target: str) -> list[str]:
    return [
        str(paths.VERILATOR_MODEL),
        str(f.verilator_prog),
        str(cfg.mem_ports),
        str(cfg.mem_w),
        str(cfg.mem_sz),
        str(cfg.mem_latency),
        str(cfg.extra_cycles),
        f"{target}_verilator",  # TEST_NAME
        str(paths.VLEN),  # VREG_W
        "0",  # NUM_TEST_CASES
        "--itrace-bin",
        str(f.rtl_trace),
    ]


def run_simulator(
    name: str, cmd: list[str], cwd: pathlib.Path, extra_env: dict | None = None, timeout: int = 900
) -> bool:
    info(f"run {name}", " ".join(cmd))
    env = {**os.environ, **(extra_env or {})}
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, env=env, cwd=str(cwd), timeout=timeout)
    except FileNotFoundError as exc:
        error(f"run {name}", f"binary not found: {exc}")
        return False
    except subprocess.TimeoutExpired:
        error(f"run {name}", "timeout")
        return False
    if proc.returncode != 0:
        error(f"run {name}", f"exited {proc.returncode}")
        for line in (proc.stderr.strip() or proc.stdout.strip()).splitlines()[-3:]:
            error(f"run {name}", line)
        return False
    for line in proc.stdout.splitlines():
        if line.startswith("[Perf] Estimated cycles"):
            info(f"run {name}", line)
    return True


# --------------------------------------------------------------------------
# One target
# --------------------------------------------------------------------------
def prepare_traces(cfg: Config, target: str) -> TargetFiles | None:
    """Run Mach-V (unless cfg.reuse_machv and its trace exists) and Verilator
    (only without a trace, or with cfg.rerun_verilator); None on failure."""
    fname = f"traces {target}"
    f = TargetFiles.of(cfg, target)
    m_cmd = machv_cmd(cfg, f)
    v_cmd = verilator_cmd(cfg, f, target)
    run_machv = not (cfg.reuse_machv and f.machv_trace.exists())
    run_verilator = cfg.rerun_verilator or not f.rtl_trace.exists()

    if cfg.dry_run:
        info(fname, f"(dry-run) MACHV_PERF_TRACE={f.machv_trace} " + " ".join(m_cmd))
        info(fname, f"(dry-run) VERILATOR{'' if run_verilator else ' (skipped, trace exists)'}: " + " ".join(v_cmd))
        return None

    for p in (f.machv_elf, f.machv_dump, f.verilator_dump, f.verilator_prog, cfg.machv, paths.INSTR_DICT):
        check_path(p)
    if run_verilator:
        check_path(paths.VERILATOR_MODEL)
    for p in (f.rtl_trace, f.machv_trace, f.diff):
        p.parent.mkdir(parents=True, exist_ok=True)

    run_cwd = cfg.trace_root / "run_cwd"
    run_cwd.mkdir(parents=True, exist_ok=True)
    ok = True
    if run_machv:
        ok = run_simulator("mach-v", m_cmd, run_cwd, {"MACHV_PERF_TRACE": str(f.machv_trace)})
    if ok and run_verilator:
        # Write to a temporary name: an interrupted run leaves no partial trace behind
        tmp = f.rtl_trace.with_suffix(".partial")
        v_cmd[-1] = str(tmp)
        ok = run_simulator("verilator", v_cmd, run_cwd, timeout=cfg.verilator_timeout)
        if ok:
            tmp.replace(f.rtl_trace)
        else:
            tmp.unlink(missing_ok=True)
    elif ok:
        info(fname, f"reusing {f.rtl_trace}")
    shutil.rmtree(run_cwd, ignore_errors=True)
    return f if ok else None


def compare_target(cfg: Config, target: str) -> "fastcomparison.CmpResult | None":
    fname = f"compare {target}"
    f = prepare_traces(cfg, target)
    if f is None:
        return None

    result, ok = None, False
    try:
        result, ok = fastcomparison.compare_fast(
            f.machv_dump,
            f.verilator_dump,
            f.machv_trace,
            f.rtl_trace,
            f.diff,
            verilator_addr_offset=VERILATOR_ADDR_OFFSET,
        )
    except (fastcomparison.ParseException, tracefmt.FormatError) as exc:
        error(fname, f"Parse failure: {exc}")

    if ok and result is not None:
        result.printout(target)
    else:
        ok = False
        error(fname, "comparison failed")

    if not cfg.keep_traces:
        # The RTL trace is kept: it is deterministic and expensive. The diff file is small.
        f.machv_trace.unlink(missing_ok=True)
    return result if ok else None


# --------------------------------------------------------------------------
# Build
# --------------------------------------------------------------------------
def is_suite_built(cfg: Config, targets: list[str]) -> bool:
    return all((cfg.suite_dir / f"{t}_machv_dump.txt").exists() for t in targets)


def ensure_suite_built(cfg: Config, targets: list[str], rebuild: bool, no_build: bool) -> bool:
    if not rebuild and is_suite_built(cfg, targets):
        return True
    if no_build:
        error("build", f"{cfg.suite} not built and --no-build set")
        return False
    if cfg.dry_run:
        info("build", f"(dry-run) would build {cfg.suite}")
        return True
    script = paths.ROOT / "scripts/setup/build_programs.sh"
    info("build", f"Building programs via {script} ...")
    proc = subprocess.run([str(script)], capture_output=True, text=True)
    if proc.returncode != 0:
        error("build", f"build_programs.sh failed with code {proc.returncode}")
        return False
    return is_suite_built(cfg, targets)


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def parse_args() -> argparse.Namespace:
    d = Config()
    p = argparse.ArgumentParser(description="Mach-V vs Verilator comparison (tmpfs traces).")
    p.add_argument("--suite", default=d.suite, choices=sorted(DEFAULT_TARGETS))
    p.add_argument("-t", "--target", action="append", help="target (repeatable); default: all of the suite")
    p.add_argument("--trace-root", default=str(d.trace_root), help="tmpfs trace root")
    p.add_argument("--machv", default=str(d.machv), help="Mach-V binary (default: build-calib interpreter)")
    p.add_argument("--jit", action="store_true", help="use the DBT binary of the build (mach-v -s -t 1)")
    p.add_argument("--keep-traces", action="store_true", help="keep the Mach-V timing trace")
    p.add_argument("--dry-run", action="store_true", help="print commands, don't run")
    p.add_argument("--rerun-verilator", action="store_true", help="run Verilator even if its trace exists")
    p.add_argument("--no-report", action="store_true", help="don't write the Markdown report to out/")
    p.add_argument(
        "--verilator-timeout", type=int, default=None, help="Verilator timeout in s (default: 900, nn-tflm: 3600)"
    )
    g = p.add_mutually_exclusive_group()
    g.add_argument("--rebuild", action="store_true", help="always (re)build the programs")
    g.add_argument("--no-build", action="store_true", help="never build; fail if the programs are not built")
    return p.parse_args()


def main() -> None:
    args = parse_args()
    cfg = Config(
        suite=args.suite,
        trace_root=pathlib.Path(args.trace_root).resolve(),
        machv=pathlib.Path(args.machv),
        keep_traces=args.keep_traces,
        dry_run=args.dry_run,
        rerun_verilator=args.rerun_verilator,
    )
    if args.verilator_timeout:
        cfg.verilator_timeout = args.verilator_timeout
    elif cfg.suite == "nn-tflm":
        cfg.verilator_timeout = 3600
    targets = args.target or DEFAULT_TARGETS[cfg.suite]
    if args.jit:
        cfg.machv, cfg.machv_args = paths.MACHV_JIT, ("-s", "-t", "1")

    ensure_trace_root(cfg.trace_root)
    if not ensure_suite_built(cfg, targets, rebuild=args.rebuild, no_build=args.no_build):
        sys.exit(1)

    results = {}
    for target in targets:
        success("runner", f"=== {target} @ zvl{paths.VLEN}b / vlane{paths.VLANE} ===")
        results[target] = compare_target(cfg, target)
        if results[target] is None and not cfg.dry_run:
            warn("runner", f"{target} failed")
    failed = [t for t, r in results.items() if r is None]

    if not cfg.dry_run and not args.no_report:
        out = report.write_report(cfg.suite, results, cfg.machv, cfg.machv_args)
        info("runner", f"Report: {out}")

    if failed and not cfg.dry_run:
        error("runner", f"{len(failed)} of {len(targets)} failed: {' '.join(failed)}")
        sys.exit(1)
    success("runner", "All comparisons completed")


if __name__ == "__main__":
    main()
