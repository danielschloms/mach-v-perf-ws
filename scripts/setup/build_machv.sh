#!/usr/bin/env bash
#
# Build Mach-V with the Vicuna2 performance model for the RTL comparison:
#   mach-v/build-calib  (--perf cv32e40x_vicuna2 --perf-trace --etiss-layout)
#
# The programs' <t>_machv ELFs use the ETISS memory layout, hence --etiss-layout.
# The first call configures (and creates the generator venv and instr_dict.json
# if missing); later calls only rebuild. After a model change, a rebuild is enough.
#
# Usage:
#   scripts/setup/build_machv.sh [--reconfigure] [-B <build dir>] [--perf <model>]

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MACHV="$(cd "${SCRIPT_DIR}/../../mach-v" && pwd)"

BUILD_DIR="${MACHV}/build-calib"
MODEL="cv32e40x_vicuna2"
RECONFIGURE=0

while [[ $# -gt 0 ]]; do
    case "$1" in
        --reconfigure) RECONFIGURE=1; shift ;;
        -B)            BUILD_DIR="$(realpath -m "$2")"; shift 2 ;;
        --perf)        MODEL="$2"; RECONFIGURE=1; shift 2 ;;
        -h|--help)     sed -n '2,12p' "${BASH_SOURCE[0]}" | sed 's/^# \{0,1\}//'; exit 0 ;;
        *) echo "Unknown option: $1" >&2; exit 1 ;;
    esac
done

GEN="${MACHV}/tools/M2-ISA-R-Perf"
if [[ ! -f "${GEN}/requirements.txt" ]]; then
    git -C "${MACHV}" submodule update --init --recursive
fi
if [[ ! -x "${GEN}/venv/bin/python" ]]; then
    python3 -m venv "${GEN}/venv"
    "${GEN}/venv/bin/pip" install -q -r "${GEN}/requirements.txt"
fi
if [[ ! -f "${MACHV}/scripts/instr_dict.json" ]]; then
    "${MACHV}/scripts/gen-encoding.sh" > /dev/null
fi

if [[ ${RECONFIGURE} -eq 1 || ! -f "${BUILD_DIR}/build.ninja" ]]; then
    "${MACHV}/scripts/tvbuild.sh" -B "${BUILD_DIR}" --perf "${MODEL}" --perf-trace --etiss-layout
else
    cmake --build "${BUILD_DIR}"
fi
