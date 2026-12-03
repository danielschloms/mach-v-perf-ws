# Builds the embench-iot benchmark suite for Mach-V (<b>_machv) and the Vicuna2
# Verilator model (<b>_verilator).
#
# The embench-iot sources are the submodule embench-iot/ at upstream 09c2ed8 with
# local-scale-factor-1.patch applied (LOCAL_SCALE_FACTOR 1 in every benchmark,
# as in perf-est-v2); scripts/setup/build_programs.sh applies it.
# boardsupport.c defines the match labels around the timed region.
#
# Variables:
#   EMBENCH_MARCH      machine arch          [default: <RISCV_ARCH>_zvl<VREG_W>b]
#   EMBENCH_MABI       machine ABI           [default: RISCV_ABI]
#   EMBENCH_OPT        -O level              [default: -O3]
#   EMBENCH_VECTORIZE  auto-vectorization (loop + SLP, RVV) [default: ON]
#   EMBENCH_MACHV      build Mach-V targets  [default: ON]
#   EMBENCH_VERILATOR  build Verilator       [default: ON]
#   EMBENCH_ONLY       build only these benchmarks (semicolon list, e.g. "crc32;md5sum")

# ---- configuration --------------------------------------------------------
# The compiler march is derived from the hardware vector configuration
# (RV32IM + zve32x + zvl<VLEN>). Override with -DEMBENCH_MARCH=...
if(NOT DEFINED RISCV_ARCH OR RISCV_ARCH STREQUAL "")
    set(RISCV_ARCH "rv32im_zve32x")
endif()
if(NOT DEFINED VREG_W OR VREG_W STREQUAL "")
    set(VREG_W "128")
endif()
set(EMBENCH_MARCH "${RISCV_ARCH}_zvl${VREG_W}b" CACHE STRING "RISC-V machine arch")
set(EMBENCH_MABI "${RISCV_ABI}" CACHE STRING "RISC-V machine ABI")
set(EMBENCH_OPT "-O3" CACHE STRING "Optimisation level")
option(EMBENCH_VECTORIZE "Auto-vectorize (loop + SLP vectorizer) for RVV" ON)
option(EMBENCH_MACHV "Build Mach-V targets" ON)
option(EMBENCH_VERILATOR "Build Vicuna2/Verilator targets" ON)

# embench-iot sources: the submodule (with local-scale-factor-1.patch).
set(EMBENCH_ROOT "${CMAKE_CURRENT_SOURCE_DIR}/embench-iot")
if(NOT EXISTS "${EMBENCH_ROOT}/support/main.c")
    message(FATAL_ERROR "embench-iot submodule not populated at ${EMBENCH_ROOT}")
endif()

# ---- common compile settings ----------------------------------------------
set(EMBENCH_CFLAGS
    "-march=${EMBENCH_MARCH}"
    "-mabi=${EMBENCH_MABI}"
    "${EMBENCH_OPT}"
    "-g"
    "-ffreestanding"
    "-Wall"
)
# Explicit, so that the vector code doesn't depend on the -O level (clang enables
# both vectorizers only from -O2). Needs a V/Zve* -march (EMBENCH_MARCH).
if(EMBENCH_VECTORIZE)
    if(NOT EMBENCH_MARCH MATCHES "(_zve|v)")
        message(FATAL_ERROR "EMBENCH_VECTORIZE needs a vector -march, got ${EMBENCH_MARCH}")
    endif()
    if(CMAKE_C_COMPILER_ID MATCHES "Clang")
        list(APPEND EMBENCH_CFLAGS "-fvectorize" "-fslp-vectorize")
    else()
        list(APPEND EMBENCH_CFLAGS "-ftree-vectorize")
    endif()
else()
    if(CMAKE_C_COMPILER_ID MATCHES "Clang")
        list(APPEND EMBENCH_CFLAGS "-fno-vectorize" "-fno-slp-vectorize")
    else()
        list(APPEND EMBENCH_CFLAGS "-fno-tree-vectorize")
    endif()
endif()
message(STATUS "embench: -march=${EMBENCH_MARCH} ${EMBENCH_OPT}, vectorize ${EMBENCH_VECTORIZE}")

# Directory of each benchmark in src/<name>.
file(GLOB EMBENCH_BENCH_DIRS LIST_DIRECTORIES true
    "${EMBENCH_ROOT}/src/*")

# ---------- function to add one benchmark for one simulator ---------------
function(add_embench_benchmark bench sim)
    set(bench_dir "${EMBENCH_ROOT}/src/${bench}")
    set(target "${bench}_${sim}")

    # All .c files of the benchmark plus the shared harness + board support.
    set(bench_srcs)
    file(GLOB bench_c "${bench_dir}/*.c")
    list(APPEND bench_srcs ${bench_c})
    list(APPEND bench_srcs
        "${EMBENCH_ROOT}/support/beebsc.c"
    )
    list(APPEND bench_srcs "${EMBENCH_ROOT}/support/main.c")
    list(APPEND bench_srcs "${CMAKE_CURRENT_SOURCE_DIR}/boardsupport.c")

    add_executable(${target} ${bench_srcs})

    target_include_directories(${target} PRIVATE
        "${EMBENCH_ROOT}/support"
        "${bench_dir}"
    )

    target_compile_options(${target} PRIVATE ${EMBENCH_CFLAGS})
    if(bench STREQUAL "wikisort")
        # libwikisort.c declares `typedef uint8_t bool;`, which is invalid under
        # C23 (bool becomes a keyword). Force C17 for this benchmark only.
        target_compile_options(${target} PRIVATE -std=gnu17)
    endif()
    target_compile_definitions(${target} PRIVATE
        WARMUP_HEAT=0
        GLOBAL_SCALE_FACTOR=1
    )

    if(sim STREQUAL "machv")
        target_link_options(${target} PRIVATE
            "-nostartfiles"
            "-T${MACHV_RUNTIME}/link.ld"
        )
        target_link_libraries(${target} PRIVATE machv_crt0 m)
    else()
        target_compile_options(${target} PRIVATE -Wno-array-bounds)
        target_link_options(${target} PRIVATE
            "-nostartfiles"
            "-T${VICUNA_RUNTIME}/link.ld"
        )
        target_link_libraries(${target} PRIVATE bsp_Vicuna m)
    endif()

    if(sim STREQUAL "verilator")
        add_custom_command(TARGET ${target}
            POST_BUILD
            COMMAND ${CMAKE_OBJCOPY} -O binary "${CMAKE_CURRENT_BINARY_DIR}/${target}" "${CMAKE_CURRENT_BINARY_DIR}/${target}.bin"
            COMMAND srec_cat "${CMAKE_CURRENT_BINARY_DIR}/${target}.bin" -binary -offset 0x0000 -byte-swap 4 -o "${CMAKE_CURRENT_BINARY_DIR}/${target}.vmem" -vmem
            COMMAND ${CMAKE_COMMAND} -E echo "${CMAKE_CURRENT_BINARY_DIR}/${target}.vmem /dev/null 0 0 /dev/null 0 0" > prog_${target}.txt
            WORKING_DIRECTORY "${CMAKE_CURRENT_BINARY_DIR}"
        )
    endif()

    # Disassemble the linked ELF for inspection.
    add_custom_command(TARGET ${target} POST_BUILD
        COMMAND "${CMAKE_OBJDUMP}" -d "${CMAKE_CURRENT_BINARY_DIR}/${target}"
        > "${bench}_${sim}_dump.txt"
    )

    set(TEST_NAME embench_${target})
    if(sim STREQUAL "machv")
        add_test(NAME ${TEST_NAME}
            COMMAND ${MACHV_SIM} ${CMAKE_CURRENT_BINARY_DIR}/${target}
            WORKING_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR})
    else()
        add_test(NAME ${TEST_NAME}
            COMMAND ${VERILATOR_MODEL}
            ${CMAKE_CURRENT_BINARY_DIR}/prog_${target}.txt
            ${MEM_PORTS} ${MEM_W} 4194304 ${MEM_LATENCY} 1 ${target} ${VREG_W} 0
            WORKING_DIRECTORY ${CMAKE_CURRENT_BINARY_DIR})
    endif()

    # The simulated benchmarks can hang on RTL bugs: cap each test.
    set_tests_properties(${TEST_NAME} PROPERTIES TIMEOUT 100)

    message(STATUS "embench: added ${target}")
endfunction()

# ---------- add the requested benchmarks -----------------------------------
foreach(bench_dir ${EMBENCH_BENCH_DIRS})
    get_filename_component(bench "${bench_dir}" NAME)
    # skip the dummy benchmark
    if(bench STREQUAL "dummy-benchmark")
        continue()
    endif()

    if(DEFINED EMBENCH_ONLY AND NOT ";${EMBENCH_ONLY};" MATCHES ";${bench};")
        continue()
    endif()

    if(EMBENCH_MACHV)
        add_embench_benchmark("${bench}" "machv")
    endif()
    if(EMBENCH_VERILATOR)
        add_embench_benchmark("${bench}" "verilator")
    endif()
endforeach()
