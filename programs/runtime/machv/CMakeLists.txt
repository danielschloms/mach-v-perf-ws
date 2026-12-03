# Runtime of the Mach-V programs: the ETISS runtime of perf-est-v2 (crt0,
# semihosting _exit, ETISS memory layout). Mach-V runs these ELFs when built with
# --etiss-layout, the same ELFs that ETISS ran, so its estimates can be checked
# against the ETISS-era results.
cmake_minimum_required(VERSION 3.10)

project(machv_crt0 C CXX ASM)

set(MACHV_LINKER "${CMAKE_CURRENT_SOURCE_DIR}/link.ld" CACHE STRING "The Mach-V linker script")

add_library(${PROJECT_NAME} STATIC
  crt0.S
  sh_exit.c
)
