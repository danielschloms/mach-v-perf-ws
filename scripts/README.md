# scripts

All scripts work from any directory. Paths and the hardware configuration
(CV32E40X + Vicuna2, zvl128b, lane width 32) are in `compare/paths.py`.

## setup/: build everything

| Script | Builds |
|---|---|
| `rtl_pins.sh check\|checkout\|pin` | RTL submodules at the commits in `rtl/rtl-pins.lock` (run `checkout` after a fresh clone) |
| `build_verilator.sh` | Verilator model `rtl/vicuna2/build/cv32e40x/rv32im_zve32x_zvl128_vl32/verilated_model` |
| `build_machv.sh` | Mach-V with the Vicuna2 model and the timing trace: `mach-v/build-calib` (`--perf cv32e40x_vicuna2 --perf-trace --etiss-layout`); later calls rebuild |
| `build_programs.sh` | `programs/build`: per simple pattern and Embench benchmark `<t>_machv` (ETISS layout, semihosting exit) and `<t>_verilator`, with `*_dump.txt`. Embench is compiled with `-O3` and explicit auto-vectorization (`-fvectorize -fslp-vectorize`, RVV for `rv32im_zve32x_zvl128b`; `--no-vectorize` turns it off). Applies `programs/src/embench-iot/local-scale-factor-1.patch` to the embench-iot submodule first. Also the muRISCV-NN suites (`--nn-only`, `--no-nn`): `nn-kernels` and `nn-tflm`, see below |

Fresh checkout:
```
git submodule update --init mach-v && git -C mach-v submodule update --init --recursive
scripts/setup/rtl_pins.sh checkout
scripts/setup/build_verilator.sh
scripts/setup/build_machv.sh
scripts/setup/build_programs.sh
```

## compare/: Mach-V vs RTL

`runner.py [--suite simple-patterns|embench-iot|nn-kernels|nn-tflm] [-t <t>]... [--jit] [--keep-traces]` runs Mach-V (timing trace via
`MACHV_PERF_TRACE`) and, if its trace doesn't exist yet, the Verilator model (`--itrace-bin`), then
matches the two per instruction (`fastcomparison.py`, streaming): CPI error, ASD and vector
statistics per unit. Each run writes a Markdown table to `out/<suite>_<timestamp>.md`
(`report.py`, gitignored; `--no-report` skips it). Traces live in `/mnt/traces_ram/mach-v-ws` (tmpfs, `$MACHV_WS_TRACES`), in a compact binary
format (`doc/trace-format.md`, `tracefmt.py`): `rtl/<t>.mvtr` (~3 B/instr, kept, deterministic),
`machv/<t>.mvtr` (~9 B/instr, deleted after the comparison unless `--keep-traces`), and
`diff/<t>.txt` with only the differing instructions. `trace.py info|dump|csv` shows a trace.

`run_verilator.py <t> [--suite …] [--vcd FILE --start N --end N] [--itrace FILE] [--commit PREFIX]`
runs one program on the Verilator model alone and prints its UART output (also takes a path to
`<t>_verilator` or `prog_<t>_verilator.txt`). `--vcd` writes a waveform over a cycle window
(`calib/vcd.py` reads it); it uses a second model built with VCD support,
`rtl/vicuna2/build/trace/…`, built by the first `--vcd` run (`build_verilator.sh --trace`).
It never touches the stored comparison traces.

Instructions are matched by PC: Mach-V's timing trace has a `PC` column, and
`decode.py` names each instruction from its encoding with riscv-opcodes names
(Mach-V's `instr_dict.json`).

## calib/: calibration

| Tool | Does |
|---|---|
| `regress.py [calib_<x>...]` | all regression patterns plus Embench `edn`: one line per pattern, total ASD (format of `results/regress_*.txt`) |
| `embench.py [<b>...]` | Embench benchmarks: CPI on both sides, error, ASD, `DESYNC` mark (format of `results/embench_*.txt`) |
| `cmp.py <t> [--suite embench-iot] [--only-diff] [--all] [--jit] [--no-machv]` | per-instruction deltas next to the disassembly; keeps the Mach-V trace (`--no-machv` reuses it) |
| `stages.py <t> <pc_hex> <n> [--suite …] [--nop] [--all-stages]` | Mach-V stage times and both deltas per instruction (reuses the kept Mach-V trace) |
| `vcd.py list\|dump` | VCD signal list / per-cycle values |
| `rebuild_regress.sh <result> [calib_<x>...]` | rebuild `build-calib`, regress, print next to the previous result |

`results/regress_<X>.txt` are Mach-V results; `results/etiss_*` the ETISS-era references from perf-est-v2.

## Suites

| Suite | Sources | Targets | Match region |
|---|---|---|---|
| `simple-patterns` | `programs/src/simple-patterns/src/*.S` | `SIMPLE_PATTERNS_TESTS` | the pattern |
| `embench-iot` | submodule + `local-scale-factor-1.patch` | `EMBENCH_IOT_TESTS` | `start_trigger` .. `stop_trigger` |
| `nn-kernels` | muRISCV-NN `Tests/TestCases` (Unity), upstream's test list | `NN_KERNELS_TESTS`, named after the kernel (`convolve_s8`) | all test cases of the program |
| `nn-tflm` | TFLM (cmsis_nn kernels on muRISCV-NN), models of muRISCV-NN's `Integration/tflm` | `NN_TFLM_TESTS`: `toy`, `aww`, `ic`, `vww` | one `Invoke()` |
| `vicuna2-bugs` | `programs/src/vicuna2_bugs/` | not compared, ctest only: the `_verilator` tests fail while the RTL bugs exist | – |

The muRISCV-NN programs (`programs/src/muriscv-nn/`) write their output into a RAM
buffer (`support/nn_support.c`), flushed after the match region (semihosting on
Mach-V, UART on the RTL), so that both sides execute the same instructions in the
region. The heap (`_sbrk`, for the tests' `malloc`) starts 64-byte aligned for the
same reason. nn-tflm: the TFLM tree is generated at configure time
(`create_tflm_tree.py`, cmsis_nn kernels), one input sample (`NN_TFLM_SAMPLE`,
default 0) is linked. Verilator takes ~7 min for `ic`/`vww` (runner timeout 3600 s
for nn-tflm, `--verilator-timeout`).

To find the first layer that computes different values on the two sides, configure a separate build directory (for example `cmake -S programs -B <dir> -DNN_TFLM_DUMP=ON -DNN_ONLY=aww …`). `-DNN_TFLM_DUMP=ON` keeps every tensor and prints one hash per tensor after the inference; `-DNN_TFLM_DUMP_BYTES=<i>` also prints all bytes of tensor `<i>`. The option changes the program, so don't use it in `programs/build`.
