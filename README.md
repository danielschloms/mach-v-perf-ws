# Mach-V Performance Estimation Workspace

Calibrates the performance estimation of [Mach-V](https://github.com/danielschloms/mach-v), a RISC-V instruction set simulator, against the Verilator simulation of the RTL. The timing models are CorePerfDSL descriptions compiled into the simulator. The goal is cycle-exact agreement with the RTL, per instruction.

Current target: **CV32E40X + Vicuna2** (RV32IM + Zve32x, `zvl128b`, 32-bit lane). Ara and other VLEN variants are out of scope for now.

This workspace replaces the ETISS-based calibration of the predecessor project (`perf-est-v2`). The model started from that project's last calibration step and reproduces its results on Mach-V.

## How it works

Every program is built twice from the same source: `<t>_machv` (Mach-V memory layout, semihosting exit) and `<t>_verilator` (Vicuna2 testbench). Both variants run the same instructions in a *match region* (between two labels).

`scripts/compare/runner.py` then works in three steps:

1. Mach-V (`mach-v/build-calib`, with the Vicuna2 model) writes a timing trace with one record per instruction.
2. The Verilator model writes its retire trace. It runs only if that trace doesn't exist yet, because RTL traces are deterministic.
3. The two traces are matched per instruction by PC. The script reports the CPI error and ASD, the sum of the absolute per-instruction cycle differences. A `DESYNC` means the instruction streams diverged.

Traces use a compact binary format ([doc/trace-format.md](doc/trace-format.md)), about 3 bytes per instruction for the RTL and 9 for Mach-V. They live on a tmpfs, `/mnt/traces_ram/mach-v-ws` by default; `$MACHV_WS_TRACES` overrides that.

## Layout

| Path | Contents |
|---|---|
| `mach-v/` | Mach-V (submodule): simulator, models in `processor-models/`, the generator `tools/M2-ISA-R-Perf/` |
| `rtl/vicuna2/` | Vicuna2 RTL submodules (pinned in `rtl/rtl-pins.lock`) and the Verilator testbench |
| `programs/` | Test programs and the two runtimes (`runtime/machv`, `runtime/verilator_vicuna2`) |
| `scripts/setup/` | Build scripts for the RTL, Mach-V and the programs |
| `scripts/compare/` | `runner.py` and the trace tools |
| `scripts/calib/` | Calibration tools: `regress.py`, `embench.py`, `cmp.py`, `stages.py`, `vcd.py`; saved results in `results/` |
| `doc/` | Trace format; a proposal for a memory hierarchy model |
| `SUMMARY.md` | Measured RTL facts and the history of model changes |
| `TODO.md` | Done and open items |
| `out/` | Comparison reports `<suite>_<timestamp>.md` (gitignored) |

[scripts/README.md](scripts/README.md) describes every script.

## Usage

### Requirements

- RISC-V GCC toolchain (`rv32im_zve32x`, newlib) as sysroot, in `$RISCV_GCC_TOOLCHAIN` or `~/opt/rv32im_zve32x`; LLVM/Clang as the compiler.
- Verilator, CMake, Ninja, Python 3, `srec_cat`.
- For Mach-V: clang and libgccjit (see the Mach-V README).
- A tmpfs at `/mnt/traces_ram`, or `$MACHV_WS_TRACES` set to another directory.

### Setup (fresh clone)

```sh
git submodule update --init mach-v && git -C mach-v submodule update --init --recursive
scripts/setup/rtl_pins.sh checkout     # RTL submodules at the pinned commits
scripts/setup/build_verilator.sh       # Verilator model
scripts/setup/build_machv.sh           # Mach-V with the Vicuna2 model: mach-v/build-calib
scripts/setup/build_programs.sh        # all suites, both variants: programs/build
```

`build_programs.sh` also initializes the program submodules. It applies the Embench patch, and on the first configure it generates the TFLM source tree (TFLM downloads its own third-party sources). `--help` lists the options, such as `--only`, `--embench-only`, `--nn-only`, `--no-nn` and `--no-vectorize`.

### Compare

```sh
scripts/compare/runner.py                              # simple patterns
scripts/compare/runner.py --suite embench-iot -t edn   # one benchmark
scripts/compare/runner.py --suite nn-kernels
scripts/compare/runner.py --suite nn-tflm -t toy
scripts/compare/runner.py --jit ...                    # Mach-V's DBT instead of the interpreter
```

Each run writes a report table to `out/`.

To run one program on the RTL alone, optionally with a waveform:

```sh
scripts/compare/run_verilator.py calib_war                                  # UART output, result
scripts/compare/run_verilator.py calib_war --vcd /tmp/war.vcd --start 100 --end 400
scripts/compare/run_verilator.py mask_logical --suite vicuna2-bugs
``` For calibration work:

| Command | Does |
|---|---|
| `scripts/calib/regress.py` | Regression set; total ASD in the format of `scripts/calib/results/regress_*.txt` |
| `scripts/calib/cmp.py <t> --only-diff` | Per-instruction deltas next to the disassembly |
| `scripts/calib/stages.py <t> <pc> <n>` | Mach-V stage times around one PC |

### Rules

- After `rtl_pins.sh checkout` of other commits, or after a testbench change, delete the RTL traces in `rtl/`.
- Mach-V's interpreter and JIT must estimate identical cycles.
- Every model change needs an RTL root cause (a waveform or a minimal pattern), logged in `SUMMARY.md`.

## Test suites

| Suite | Programs | Match region | Source |
|---|---|---|---|
| `simple-patterns` | 41 hand-written assembly micro-benchmarks (`calib_*`: dependencies, vector units, LMUL, load/store, …) | the pattern | `programs/src/simple-patterns/src/*.S` |
| `embench-iot` | 19 Embench IoT benchmarks (18 compared: statemate is excluded, as in perf-est-v2), `-O3` with auto-vectorization (RVV), `LOCAL_SCALE_FACTOR 1` (patch) | `start_trigger` … `stop_trigger` | Embench IoT submodule |
| `nn-kernels` | The 26 kernel unit tests of muRISCV-NN (convolution, depthwise, fully connected, pooling, softmax, LSTM, SVDF, …), Unity framework | all test cases of a program | muRISCV-NN `Tests/TestCases` |
| `nn-tflm` | Four int8 networks: `toy` (anomaly detection autoencoder), `aww` (keyword spotting, DS-CNN), `ic` (image classification, ResNet), `vww` (visual wake words, MobileNetV1). They run on TFLM, whose `cmsis_nn` kernels call muRISCV-NN. One input sample. | one `Invoke()` | muRISCV-NN `Integration/tflm` (MLPerf Tiny models) |

`programs/src/vicuna2_bugs/` holds minimal reproducers of functional RTL bugs found along the way (`ctest --test-dir programs/build -R vicuna2-bugs`); see its [README](programs/src/vicuna2_bugs/README.md).

The regression set (`regress.py`) is 39 of the simple patterns plus Embench `edn`.

The muRISCV-NN programs write their output to a RAM buffer and flush it only after the match region: semihosting on Mach-V, the UART on the RTL. Their heap and `.bss` start 64-byte aligned. Both measures make the two variants execute the same instructions.

## Status (2026-12-03)

**Model.** The model is unchanged from the last ETISS calibration step. The regression total ASD is 46 (`results/regress_A.txt`), identical to the ETISS-era result.

**simple-patterns.** All patterns run on both sides; 16 of the total ASD comes from `edn`.

**embench-iot.** All 18 compared benchmarks run:
- 10 are cycle-exact; most of the rest are within ±0.2 % CPI.
- picojpeg: −3.5 %.
- qrduino: −2.9 %, with a DESYNC caused by a known RTL issue.

**nn-kernels.** 23 of the 26 tests compare; the timing model is not yet adapted to them.
- Exact: relu, relu6, maxpool s8/s16, softmax.
- Most others are within ±5 % CPI.
- The largest errors are fully_connected_s16 (−12 %), convolve_s16 (−11 %) and lstm_s16 (−10 %).
- The RTL fails avgpool_s8/s16 (timeout) and svdf_s8 (stall).

**nn-tflm.**
- `toy` compares cleanly (CPI +13.8 %).
- `aww`, `ic` and `vww` desync because the RTL computes different int8 values; Mach-V and QEMU agree with each other, and top-1 is still correct on the RTL. Two RTL bugs, each with a minimal pattern:
  - **WAR hazard (aww, vww):** a vector load overwrites a source register of a running `vmacc` (in `muriscv_nn_mat_mul_core_1x_s8`).
  - **Mask-logical instructions (ic):** `vmnot.m`/`vmset.m` write only vl − 4 mask bits (in the rounding of `muriscv_nn_avgpool_s8`).

The open RTL issues, Mach-V bugs and next steps are in [TODO.md](TODO.md).

## Third-party repositories

| Component | Repository | Used for |
|---|---|---|
| Mach-V | [danielschloms/mach-v](https://github.com/danielschloms/mach-v) | Simulator with the performance models |
| M2-ISA-R-Perf (fork) | [danielschloms/M2-ISA-R-Perf](https://github.com/danielschloms/M2-ISA-R-Perf), upstream [tum-ei-eda/M2-ISA-R-Perf](https://github.com/tum-ei-eda/M2-ISA-R-Perf) | CorePerfDSL → C++/libgccjit model generator (in `mach-v/tools/`) |
| softvector (fork) | [danielschloms/softvector](https://github.com/danielschloms/softvector) | RVV semantics in Mach-V (in `mach-v/mach-v/thirdparty/`) |
| Vicuna2 | [vproc/vicuna2_core](https://github.com/vproc/vicuna2_core) | Vector coprocessor RTL |
| CV32E40X (with F/Zfh) | [ParkerJones567/cv32e40x_f_zhf](https://github.com/ParkerJones567/cv32e40x_f_zhf), upstream [openhwgroup/cv32e40x](https://github.com/openhwgroup/cv32e40x) | Scalar core RTL |
| fpu_ss | [ParkerJones567/fpu_ss](https://github.com/ParkerJones567/fpu_ss) | FPU subsystem RTL |
| CVA6 (CV32A60X) | [ParkerJones567/cva6](https://github.com/ParkerJones567/cva6) | Checked out with the RTL pins; not used (Ara/CV32A60X out of scope) |
| CVFPU, common_cells | [openhwgroup/cvfpu](https://github.com/openhwgroup/cvfpu), [pulp-platform/common_cells](https://github.com/pulp-platform/common_cells) | Nested RTL dependencies |
| Verilator | [verilator/verilator](https://github.com/verilator/verilator) | RTL simulation |
| Embench IoT | [embench/embench-iot](https://github.com/embench/embench-iot) | Suite `embench-iot` |
| muRISCV-NN | [tum-ei-eda/muriscv-nn](https://github.com/tum-ei-eda/muriscv-nn) | Suites `nn-kernels` and `nn-tflm` (kernels, tests, models) |
| TensorFlow Lite Micro | [tensorflow/tflite-micro](https://github.com/tensorflow/tflite-micro) | Inference framework of `nn-tflm` |
| Unity | [ThrowTheSwitch/Unity](https://github.com/ThrowTheSwitch/Unity) | Test framework of `nn-kernels` |
| QEMU | [qemu.org](https://www.qemu.org) | Third functional reference when Mach-V and the RTL disagree (not part of the flow) |

The submodule commits are recorded in the workspace (`git submodule status`) and, for the RTL, in `rtl/rtl-pins.lock`.

## References

**Vicuna2**: J. P. Jones, P. van Kempen, D. Mueller-Gritschneder, "Vicuna2.0: RISC-V Embedded Vector Unit with Half-Precision Floating-Point Support for TinyML", Austrochip 2025, pp. 69–72. [doi:10.1109/Austrochip67945.2025.11183718](https://doi.org/10.1109/Austrochip67945.2025.11183718)

```bibtex
@inproceedings{jones2025vicuna2,
  author    = {Jones, Jefferson Parker and van Kempen, Philipp and Mueller-Gritschneder, Daniel},
  title     = {Vicuna2.0: RISC-V Embedded Vector Unit with Half-Precision Floating-Point Support for TinyML},
  booktitle = {Austrochip},
  year      = {2025},
  pages     = {69--72},
  doi       = {10.1109/Austrochip67945.2025.11183718}
}
```

**Vicuna** (the original coprocessor): M. Platzer, P. Puschner, "Vicuna: A Timing-Predictable RISC-V Vector Coprocessor for Scalable Parallel Computation", ECRTS 2021, LIPIcs vol. 196. [doi:10.4230/LIPIcs.ECRTS.2021.1](https://doi.org/10.4230/LIPIcs.ECRTS.2021.1)

**muRISCV-NN**: P. van Kempen, J. P. Jones, D. Mueller-Gritschneder, U. Schlichtmann, "muRISCV-NN: Challenging Zve32x Autovectorization with TinyML Inference Library for RISC-V Vector Extension", CF '24 Companion, pp. 75–78. [doi:10.1145/3637543.3652878](https://doi.org/10.1145/3637543.3652878)

```bibtex
@inproceedings{vankempen2024muriscvnn,
  author    = {van Kempen, Philipp and Jones, Jefferson Parker and Mueller-Gritschneder, Daniel and Schlichtmann, Ulf},
  title     = {muRISCV-NN: Challenging Zve32x Autovectorization with TinyML Inference Library for RISC-V Vector Extension},
  booktitle = {Proceedings of the 21st ACM International Conference on Computing Frontiers Workshops and Special Sessions},
  series    = {CF '24 Companion},
  year      = {2024},
  pages     = {75--78},
  publisher = {ACM},
  doi       = {10.1145/3637543.3652878}
}
```

**CorePerfDSL / M2-ISA-R-Perf**: C. Foik, R. Kunzelmann, D. Mueller-Gritschneder, U. Schlichtmann, "Flexible Generation of Fast and Accurate Software Performance Simulators From Compact Processor Descriptions", IEEE TCAD 43(11):4130–4141, 2024. [doi:10.1109/TCAD.2024.3445255](https://doi.org/10.1109/TCAD.2024.3445255). The language was introduced in C. Foik, D. Mueller-Gritschneder, U. Schlichtmann, "CorePerfDSL: A Flexible Processor Description Language for Software Performance Simulation", FDL 2022.

```bibtex
@article{foik2024flexible,
  author  = {Foik, Conrad and Kunzelmann, Robert and Mueller-Gritschneder, Daniel and Schlichtmann, Ulf},
  title   = {Flexible Generation of Fast and Accurate Software Performance Simulators From Compact Processor Descriptions},
  journal = {IEEE Transactions on Computer-Aided Design of Integrated Circuits and Systems},
  volume  = {43},
  number  = {11},
  pages   = {4130--4141},
  year    = {2024},
  doi     = {10.1109/TCAD.2024.3445255}
}
```

**Performance estimation for vector coprocessors** (the ETISS-era predecessor of this workspace): D. Schloms, "Fast Simulation and Performance Estimation for Vector Co-Processors", diploma thesis, TU Wien, 2025. [doi:10.34726/hss.2025.131180](https://doi.org/10.34726/hss.2025.131180)

**TensorFlow Lite Micro**: R. David, J. Duke, A. Jain, V. Janapa Reddi, N. Jeffries, J. Li, N. Kreeger, I. Nappier, M. Natraj, S. Regev, R. Rhodes, T. Wang, P. Warden, "TensorFlow Lite Micro: Embedded Machine Learning for TinyML Systems", Proceedings of Machine Learning and Systems 3 (MLSys 2021). [arXiv:2010.08678](https://arxiv.org/abs/2010.08678)

```bibtex
@inproceedings{david2021tflm,
  author    = {David, Robert and Duke, Jared and Jain, Advait and Janapa Reddi, Vijay and Jeffries, Nat and Li, Jian and Kreeger, Nick and Nappier, Ian and Natraj, Meghna and Regev, Shlomi and Rhodes, Rocky and Wang, Tiezhen and Warden, Pete},
  title     = {TensorFlow Lite Micro: Embedded Machine Learning for TinyML Systems},
  booktitle = {Proceedings of Machine Learning and Systems},
  volume    = {3},
  year      = {2021}
}
```

**MLPerf Tiny** (the models of `nn-tflm`): C. Banbury et al., "MLPerf Tiny Benchmark", NeurIPS 2021 Datasets and Benchmarks Track. [arXiv:2106.07597](https://arxiv.org/abs/2106.07597)

```bibtex
@inproceedings{banbury2021mlperftiny,
  author    = {Banbury, Colby and Janapa Reddi, Vijay and others},
  title     = {MLPerf Tiny Benchmark},
  booktitle = {Proceedings of the Neural Information Processing Systems Track on Datasets and Benchmarks},
  year      = {2021}
}
```

**Embench**: D. Patterson, J. Bennett, P. Dabbelt, C. Garlati, G. S. Madhusudan, T. Mudge, "Embench™: An Evolving Benchmark Suite for Embedded IoT Computers from an Academic-Industrial Cooperative: Towards the Long Overdue and Deserved Demise of Dhrystone", RISC-V Workshop Zürich, 2019 (talk, as cited by the Embench README). A later article: D. Patterson et al., "Embench IOT 2.0 and DSP 1.0: Modern Embedded Computing Benchmarks", IEEE Computer, [doi:10.1109/MC.2024.3511352](https://doi.org/10.1109/MC.2024.3511352).

The CV32E40X, Unity and Verilator have no academic citation of their own; cite their repositories.
