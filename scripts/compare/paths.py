"""All paths of the Mach-V vs RTL comparison, in one place.

Trace layout (tmpfs; override the root with $MACHV_WS_TRACES):
    <root>/verilator/<t>_Verilator_trace.txt   RTL retire trace (deterministic, reused)
    <root>/machv/<t>_machv_timing.csv          Mach-V timing trace (MACHV_PERF_TRACE)
    <root>/match/<t>_<vlen>x<vlane>_match.txt  per-instruction comparison
"""

import os
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[2]

# Hardware configuration (zvl128b only for now)
SCALAR_CORE = "cv32e40x"
RISCV_ARCH = "rv32im_zve32x"
VLEN = 128
VLANE = 32

# Programs (scripts/setup/build_programs.sh)
PROGRAMS_BUILD = ROOT / "programs/build"
SUITE_DIRS = {"simple-patterns": "simple-patterns", "embench-iot": "embench-iot"}


def suite_dir(suite: str) -> pathlib.Path:
    return PROGRAMS_BUILD / "src" / SUITE_DIRS.get(suite, suite)


# Verilator model (scripts/setup/build_verilator.sh)
VERILATOR_MODEL = (
    ROOT / "rtl/vicuna2/build" / SCALAR_CORE / f"{RISCV_ARCH}_zvl{VLEN}_vl{VLANE}" / "verilated_model"
)

# Mach-V with the Vicuna2 model and the timing trace (scripts/setup/build_machv.sh)
MACHV_DIR = ROOT / "mach-v"
MACHV_BUILD = pathlib.Path(os.environ.get("MACHV_BUILD", MACHV_DIR / "build-calib"))
MACHV_INTERP = MACHV_BUILD / "src/mach-v-interpreted"
MACHV_JIT = MACHV_BUILD / "src/mach-v"
# riscv-opcodes instruction table (mach-v/scripts/gen-encoding.sh): names = Mach-V InsnIds
INSTR_DICT = MACHV_DIR / "scripts/instr_dict.json"

# Traces
TRACE_ROOT = pathlib.Path(os.environ.get("MACHV_WS_TRACES", "/mnt/traces_ram/mach-v-ws"))


def verilator_trace(t: str, root: pathlib.Path = TRACE_ROOT) -> pathlib.Path:
    return root / "verilator" / f"{t}_Verilator_trace.txt"


def machv_timing(t: str, root: pathlib.Path = TRACE_ROOT) -> pathlib.Path:
    return root / "machv" / f"{t}_machv_timing.csv"


def match_file(t: str, root: pathlib.Path = TRACE_ROOT) -> pathlib.Path:
    return root / "match" / f"{t}_{VLEN}x{VLANE}_match.txt"


# Reports of runner.py (Markdown tables; gitignored)
OUT_DIR = ROOT / "out"

# Results of the calibration tools
CALIB_RESULTS = ROOT / "scripts/calib/results"
