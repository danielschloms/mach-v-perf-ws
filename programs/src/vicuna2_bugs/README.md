# Vicuna2 RTL bug reproducers

Minimal programs for functional bugs in the Vicuna2 RTL (pins in `rtl/rtl-pins.lock`, CV32E40X + Vicuna2, zvl128b). They were found while tracing why the nn-tflm networks aww, ic and vww compute different values on the RTL than on Mach-V and QEMU. Mach-V is right in every case.

Each program runs a test sequence (in `<name>.S`, or a muRISCV-NN kernel), prints its results and returns the number of wrong ones. The comments in each file say what should happen and what the RTL does instead.

| Program | Bug | Found in |
|---|---|---|
| `war_vmacc_vle` | WAR hazard: after `vmacc.vv v8,v0,v24` (e32/m8), a `vle8.v v6` overwrites v6/v7 before the multiplier has read them. Elements 24–31 use the loaded bytes. ALU writes, and loads into early registers of the group, are read correctly. The dispatcher has no WAR check (SUMMARY.md). | `muriscv_nn_mat_mul_core_1x_s8`, the leftover row of the 1×1 convolution (aww op 2, vww op 24) |
| `kernel_mat_mul_core_1x_s8` | The same in the kernel: `sum` is wrong, `acc` is right. | |
| `mask_logical` | `vmset.m`/`vmnot.m` (`vmxnor.mm`/`vmnand.mm`) write only vl − 4 mask bits, at every SEW/LMUL tried. `vmsgt.vi` writes all vl bits. | `muriscv_nn_avgpool_s8`, rounding (ic op 12) |
| `mask_logical_avgpool` | The same in the kernel's rounding sequence (verbatim): the last 4 elements are not rounded. | |
| `kernel_avgpool_s8` | The same in the kernel, with ic's shape (8×8×64): one channel is off by one. | |
| `vsm_assert` | `vsm.v` aborts the RTL with the assertion `fifo_v3 empty_read`. That is the same assertion as TFLM's auto-vectorized strided stores. | while narrowing down `mask_logical` |

## Build and run

The programs are part of the normal program build (suite `vicuna2-bugs`; `programs/src/CMakeLists.txt`). They use nn_support, muRISCV-NN and `nn_link_program` of `programs/src/muriscv-nn/`.

```sh
scripts/setup/build_programs.sh
ctest --test-dir programs/build -R vicuna2-bugs --output-on-failure
```

The `_machv` tests pass. The `_verilator` tests fail as long as the bugs exist.

Binaries and disassembly: `programs/build/src/vicuna2_bugs/<name>_{machv,verilator}[_dump.txt]`. To run one by hand, use the command `ctest -R <name> -N -V` prints.
