# Cross-compiles the programs under programs/src twice:
#   <t>_machv      for Mach-V (ETISS memory layout: ROM 0x100000, RAM 0x200000,
#                  semihosting exit; Mach-V built with --etiss-layout)
#   <t>_verilator  for the Vicuna2 Verilator model (CV32E40X + Vicuna2)
#
# Build with scripts/setup/build_programs.sh (LLVM/Clang, cmake/toolchain-llvm.cmake).
#
# Variables:
#   SCALAR_CORE       scalar core                          [default: cv32e40x]
#   RISCV_ARCH        RISC-V architecture config           [default: rv32im_zve32x]
#   VREG_W            vector register width / VLEN (bits)  [default: 128]
#   VLANE_W           vector lane width (bits)             [default: 32]
#   VMEM_W / VMEM_PORTS               vector memory interface config
#   MEM_W / MEM_PORTS / MEM_LATENCY   data memory interface config
#   MACHV_SIM         Mach-V binary for ctest  [default: mach-v/build-calib/src/mach-v-interpreted]

cmake_minimum_required(VERSION 3.16)

if(NOT CMAKE_C_COMPILER)
    set(CMAKE_C_COMPILER "riscv32-unknown-elf-gcc" CACHE STRING "C compiler")
endif()
if(NOT CMAKE_ASM_COMPILER)
    set(CMAKE_ASM_COMPILER "riscv32-unknown-elf-gcc" CACHE STRING "Assembler")
endif()
if(NOT CMAKE_CXX_COMPILER)
    set(CMAKE_CXX_COMPILER "riscv32-unknown-elf-g++" CACHE STRING "C++ compiler")
endif()

project(machv_perf_programs C CXX ASM)

enable_testing()

# ---- hardware configuration (must match rtl/vicuna2/vector_config.cmake) ---
set(SCALAR_CORE "cv32e40x" CACHE STRING "Scalar core")
set(RISCV_ARCH "rv32im_zve32x" CACHE STRING "RISC-V architecture config")
set(RISCV_ABI "ilp32" CACHE STRING "RISC-V ABI")
set(VREG_W "128" CACHE STRING "Vector register width (VLEN) in bits")
set(VLANE_W "32" CACHE STRING "Vector lane width in bits")
set(VMEM_W "32" CACHE STRING "Vector memory interface width (bits)")
set(VMEM_PORTS "1" CACHE STRING "Number of vector memory ports")
set(MEM_W "32" CACHE STRING "Data memory interface width (bits)")
set(MEM_PORTS "1" CACHE STRING "Number of data memory ports")
set(MEM_LATENCY "1" CACHE STRING "Data memory latency (cycles)")

# ---- shared per-simulator runtime (crt0 + linker script) ------------------
set(MACHV_RUNTIME  "${CMAKE_CURRENT_SOURCE_DIR}/runtime/machv")
set(VICUNA_RUNTIME "${CMAKE_CURRENT_SOURCE_DIR}/runtime/verilator_vicuna2")

# ---- simulators ------------------------------------------------------------
set(REPO_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/..")

# Mach-V with the Vicuna2 model (scripts/setup/build_machv.sh)
set(MACHV_SIM "${REPO_ROOT}/mach-v/build-calib/src/mach-v-interpreted" CACHE FILEPATH "Mach-V binary for ctest")

# Verilator model, at a path that encodes the HW configuration
# (scripts/setup/build_verilator.sh)
set(VERILATOR_SIM_BUILD
    "${REPO_ROOT}/rtl/vicuna2/build/${SCALAR_CORE}/${RISCV_ARCH}_zvl${VREG_W}_vl${VLANE_W}")
set(VERILATOR_MODEL "${VERILATOR_SIM_BUILD}/verilated_model")

# ---- runtime libraries -----------------------------------------------------
add_subdirectory(runtime/machv)
add_subdirectory(runtime/verilator_vicuna2)

# ---- program suites --------------------------------------------------------
add_subdirectory(src)
