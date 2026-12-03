# scripts

All scripts work from any directory. Paths and the hardware configuration
(CV32E40X + Vicuna2, zvl128b, lane width 32) are in `compare/paths.py`.

## setup/: build everything

| Script | Builds |
|---|---|
| `rtl_pins.sh check\|checkout\|pin` | RTL submodules at the commits in `rtl/rtl-pins.lock` (run `checkout` after a fresh clone) |
| `build_verilator.sh` | Verilator model `rtl/vicuna2/build/cv32e40x/rv32im_zve32x_zvl128_vl32/verilated_model` |
| `build_machv.sh` | Mach-V with the Vicuna2 model and the timing trace: `mach-v/build-calib` (`--perf cv32e40x_vicuna2 --perf-trace --etiss-layout`); later calls rebuild |
| `build_programs.sh` | `programs/build`: per simple pattern and Embench benchmark `<t>_machv` (ETISS layout, semihosting exit) and `<t>_verilator`, with `*_dump.txt`. Embench is compiled with `-O3` and explicit auto-vectorization (`-fvectorize -fslp-vectorize`, RVV for `rv32im_zve32x_zvl128b`; `--no-vectorize` turns it off). Applies `programs/src/embench-iot/local-scale-factor-1.patch` to the embench-iot submodule first |

Fresh checkout:
```
git submodule update --init mach-v && git -C mach-v submodule update --init --recursive
scripts/setup/rtl_pins.sh checkout
scripts/setup/build_verilator.sh
scripts/setup/build_machv.sh
scripts/setup/build_programs.sh
```

## compare/: Mach-V vs RTL

`runner.py [--suite simple-patterns|embench-iot] [-t <t>]... [--jit] [--keep-traces]` runs Mach-V (timing trace via
`MACHV_PERF_TRACE`) and, if its trace doesn't exist yet, the Verilator model, then
matches the two per instruction (`fastcomparison.py`): CPI error, ASD and vector
statistics per unit. Each run writes a Markdown table to `out/<suite>_<timestamp>.md`
(`report.py`, gitignored; `--no-report` skips it). Traces live in `/mnt/traces_ram/mach-v-ws` (tmpfs, `$MACHV_WS_TRACES`):
`verilator/` (kept, deterministic), `machv/`, `match/`.

Instructions are matched by PC: Mach-V's timing trace has a `PC` column, and
`decode.py` names each instruction from its encoding with riscv-opcodes names
(Mach-V's `instr_dict.json`).

## calib/: calibration

| Tool | Does |
|---|---|
| `regress.py [calib_<x>...]` | all regression patterns plus Embench `edn`: one line per pattern, total ASD (format of `results/regress_*.txt`) |
| `embench.py [<b>...]` | Embench benchmarks: CPI on both sides, error, ASD, `DESYNC` mark (format of `results/embench_*.txt`) |
| `cmp.py <t> [--suite embench-iot] [--only-diff] [--all] [--jit] [--no-machv]` | per-instruction deltas next to the disassembly; keeps the match file |
| `stages.py <t> <pc_hex> <n> [nop]` | Mach-V stage times per instruction from the match file |
| `vcd.py list\|dump` | VCD signal list / per-cycle values |
| `rebuild_regress.sh <result> [calib_<x>...]` | rebuild `build-calib`, regress, print next to the previous result |

`results/regress_<X>.txt` are Mach-V results; `results/etiss_*` the ETISS-era references from perf-est-v2.
