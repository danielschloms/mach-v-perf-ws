#!/usr/bin/env bash
#
# Build the programs under programs/ (LLVM/Clang with the RISC-V GCC toolchain as
# sysroot, programs/cmake/toolchain-llvm.cmake) for Mach-V (<t>_machv) and the
# Vicuna2 Verilator model (<t>_verilator).
#
# Source:    programs/
# Build dir: programs/build   (override with --build-root)
#
# Usage:
#   scripts/setup/build_programs.sh [options]
#
# Options:
#   --vlen <bits>          VLEN (VREG_W)                       [default: 128]
#   --lane-width <bits>    Vector lane width (VLANE_W)         [default: 32]
#   --only <list>          Only these simple patterns (semicolon list, e.g. "crit_toy;load_store")
#   --embench-only <list>  Only these Embench benchmarks (semicolon list, e.g. "edn;crc32")
#   --nn-only <list>       Only these nn-kernels/nn-tflm programs (semicolon list, e.g. "convolve_s8;aww")
#   --no-nn                Skip the muRISCV-NN suites (nn-kernels, nn-tflm)
#   --opt <flags>          Embench optimisation level              [default: -O3]
#   --no-vectorize         Embench without auto-vectorization      [default: vectorized]
#   --no-machv             Skip the Mach-V targets
#   --no-verilator         Skip the Verilator targets
#   --build-root <path>    Build directory                     [default: programs/build]
#   --configure-only       Only run the CMake configure step
#   --jobs <n>             Parallel build jobs                 [default: nproc]
#   --help|-h              Show this help
#
# The RISC-V GCC toolchain is $RISCV_GCC_TOOLCHAIN or ~/opt/rv32im_zve32x.
# The first configure of nn-tflm generates the TFLM source tree (downloads
# TFLM's third-party sources into the tflite-micro submodule).
# Before configuring, programs/src/embench-iot/local-scale-factor-1.patch is
# applied to the embench-iot submodule unless it already is.

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
REPO_ROOT="$(cd "${SCRIPT_DIR}/../.." && pwd)"
SOURCE_DIR="${REPO_ROOT}/programs"

VREG_W="${VREG_W:-128}"
VLANE_W="${VLANE_W:-32}"
MACHV=ON
VERILATOR=ON
ONLY=""
EMBENCH_ONLY=""
NN_ONLY=""
NN=ON
EMBENCH_OPT="-O3"
EMBENCH_VECTORIZE=ON
BUILD_DIR="${SOURCE_DIR}/build"
JOBS="$(nproc 2>/dev/null || echo 1)"
CONFIGURE_ONLY=0

usage() { sed -n '2,33p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; }

while [[ $# -gt 0 ]]; do
    case "$1" in
        --vlen)           VREG_W="$2"; shift 2 ;;
        --lane-width)     VLANE_W="$2"; shift 2 ;;
        --only)           ONLY="$2"; shift 2 ;;
        --embench-only)   EMBENCH_ONLY="$2"; shift 2 ;;
        --nn-only)        NN_ONLY="$2"; shift 2 ;;
        --no-nn)          NN=OFF; shift ;;
        --opt)            EMBENCH_OPT="$2"; shift 2 ;;
        --no-vectorize)   EMBENCH_VECTORIZE=OFF; shift ;;
        --no-machv)       MACHV=OFF; shift ;;
        --no-verilator)   VERILATOR=OFF; shift ;;
        --build-root)     BUILD_DIR="$2"; shift 2 ;;
        --configure-only) CONFIGURE_ONLY=1; shift ;;
        --jobs)           JOBS="$2"; shift 2 ;;
        --help|-h)        usage; exit 0 ;;
        *) echo "Unknown option: $1" >&2; usage >&2; exit 1 ;;
    esac
done

# Embench sources: upstream submodule + local patch (as in perf-est-v2)
EMBENCH_SRC="${SOURCE_DIR}/src/embench-iot/embench-iot"
EMBENCH_PATCH="${SOURCE_DIR}/src/embench-iot/local-scale-factor-1.patch"
if [[ ! -f "${EMBENCH_SRC}/support/main.c" ]]; then
    git -C "${REPO_ROOT}" submodule update --init programs/src/embench-iot/embench-iot
fi
if ! git -C "${EMBENCH_SRC}" apply --reverse --check "${EMBENCH_PATCH}" 2>/dev/null; then
    echo "--> applying ${EMBENCH_PATCH#${REPO_ROOT}/}"
    git -C "${EMBENCH_SRC}" apply "${EMBENCH_PATCH}"
fi

# muRISCV-NN with its Unity and tflite-micro (submodules)
if [[ "${NN}" == ON ]]; then
    for sub in muriscv-nn unity tflite-micro; do
        if [[ -z "$(ls -A "${SOURCE_DIR}/src/muriscv-nn/${sub}" 2>/dev/null)" ]]; then
            git -C "${REPO_ROOT}" submodule update --init "programs/src/muriscv-nn/${sub}"
        fi
    done
fi

CMAKE_ARGS=(
    -S "${SOURCE_DIR}"
    -B "${BUILD_DIR}"
    -DCMAKE_BUILD_TYPE=
    "-DCMAKE_TOOLCHAIN_FILE=${SOURCE_DIR}/cmake/toolchain-llvm.cmake"
    "-DVREG_W=${VREG_W}"
    "-DVLANE_W=${VLANE_W}"
    "-DSIMPLE_MACHV=${MACHV}"
    "-DSIMPLE_VERILATOR=${VERILATOR}"
    "-DEMBENCH_MACHV=${MACHV}"
    "-DEMBENCH_VERILATOR=${VERILATOR}"
    "-DEMBENCH_OPT=${EMBENCH_OPT}"
    "-DEMBENCH_VECTORIZE=${EMBENCH_VECTORIZE}"
    "-DNN_KERNELS=${NN}"
    "-DNN_TFLM=${NN}"
    "-DNN_MACHV=${MACHV}"
    "-DNN_VERILATOR=${VERILATOR}"
)
if [[ -n "${ONLY}" ]]; then
    CMAKE_ARGS+=("-DSIMPLE_ONLY=${ONLY}")
else
    CMAKE_ARGS+=("-USIMPLE_ONLY")
fi
if [[ -n "${EMBENCH_ONLY}" ]]; then
    CMAKE_ARGS+=("-DEMBENCH_ONLY=${EMBENCH_ONLY}")
else
    CMAKE_ARGS+=("-UEMBENCH_ONLY")
fi

if [[ -n "${NN_ONLY}" ]]; then
    CMAKE_ARGS+=("-DNN_ONLY=${NN_ONLY}")
else
    CMAKE_ARGS+=("-UNN_ONLY")
fi

echo "--> cmake ${CMAKE_ARGS[*]}"
cmake "${CMAKE_ARGS[@]}"
[[ "${CONFIGURE_ONLY}" -eq 1 ]] && { echo "Configure done (skipping build)."; exit 0; }

cmake --build "${BUILD_DIR}" --parallel "${JOBS}"
echo "Programs built in ${BUILD_DIR}"
