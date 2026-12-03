# Suite nn-tflm: int8 networks (MLPerf Tiny: aww, ic, toy, vww; models and data
# from muRISCV-NN's Integration/tflm) on TFLM with the cmsis_nn kernels, which
# call muRISCV-NN through its CMSIS-NN compatible headers.
#
# TFLM sources: a tree generated from the tflite-micro submodule at configure
# time (create_tflm_tree.py with OPTIMIZED_KERNEL_DIR=cmsis_nn, as muRISCV-NN's
# download_tflm.sh does; it downloads flatbuffers, gemmlowp, ruy, kissfft and
# CMSIS-NN into the submodule's tools/make/downloads). CMSIS-NN itself is not
# built: muriscvnn replaces it.
#
# One program per model (main.cpp): AllocateTensors() and the input copy before
# the match region, one Invoke() inside, the top-1 check against the reference
# after it. Only the first input sample (NN_TFLM_SAMPLE) is linked.
#
# Variables:
#   NN_TFLM_MODELS  models to build      [default: toy;aww;ic;vww]
#   NN_TFLM_SAMPLE  input sample (0..24) [default: 0]
#   NN_TFLM_DUMP    debug: keep all tensors, print a hash per tensor after the
#                   inference (changes the program: use a separate build dir)
#                   [default: OFF]
#   NN_TFLM_DUMP_BYTES  with NN_TFLM_DUMP: also print all bytes of this tensor
#                   (index; the output buffer grows to 64 KiB) [default: none]

set(NN_TFLM_MODELS "toy;aww;ic;vww" CACHE STRING "nn-tflm models")
set(NN_TFLM_SAMPLE "0" CACHE STRING "nn-tflm input sample (0..24)")
option(NN_TFLM_DUMP "nn-tflm: print a hash of every tensor after the inference (debug)" OFF)
set(NN_TFLM_DUMP_BYTES "" CACHE STRING "nn-tflm: with NN_TFLM_DUMP, print all bytes of this tensor (debug)")
if(NN_TFLM_DUMP AND NOT NN_TFLM_DUMP_BYTES STREQUAL "")
    target_compile_definitions(nn_support PRIVATE NN_OUT_SIZE=65536)
endif()

set(TFLM_SRC_DIR "${CMAKE_CURRENT_SOURCE_DIR}/../tflite-micro")
set(TFLM_TREE "${CMAKE_CURRENT_BINARY_DIR}/tflm-tree")
set(NN_TFLM_DATA "${NN_ROOT}/Integration/tflm")

# ---- generate the TFLM tree (once per tflite-micro commit) ----------------
execute_process(COMMAND git -C "${TFLM_SRC_DIR}" rev-parse HEAD
    OUTPUT_VARIABLE _tflm_rev OUTPUT_STRIP_TRAILING_WHITESPACE)
set(_stamp "${TFLM_TREE}/.tflm-rev")
set(_have_rev "")
if(EXISTS "${_stamp}")
    file(READ "${_stamp}" _have_rev)
endif()
if(NOT _have_rev STREQUAL _tflm_rev)
    message(STATUS "nn-tflm: generating the TFLM tree (tflite-micro ${_tflm_rev}) ...")
    file(REMOVE_RECURSE "${TFLM_TREE}")
    find_package(Python3 REQUIRED COMPONENTS Interpreter)
    execute_process(
        COMMAND "${Python3_EXECUTABLE}" tensorflow/lite/micro/tools/project_generation/create_tflm_tree.py
                "${TFLM_TREE}" "--makefile_options=OPTIMIZED_KERNEL_DIR=cmsis_nn"
        WORKING_DIRECTORY "${TFLM_SRC_DIR}"
        RESULT_VARIABLE _rc
        OUTPUT_FILE "${CMAKE_CURRENT_BINARY_DIR}/tflm-tree.log"
        ERROR_FILE "${CMAKE_CURRENT_BINARY_DIR}/tflm-tree.log")
    if(NOT _rc EQUAL 0)
        message(FATAL_ERROR "nn-tflm: create_tflm_tree.py failed, see ${CMAKE_CURRENT_BINARY_DIR}/tflm-tree.log")
    endif()
    file(WRITE "${_stamp}" "${_tflm_rev}")
endif()

# ---- TFLM library ---------------------------------------------------------
# All framework and kernel sources of the tree, without the tests, the host
# DebugLog (main.cpp has one), the signal library and the bundled CMSIS-NN.
file(GLOB_RECURSE TFLM_SRCS "${TFLM_TREE}/tensorflow/*.cc" "${TFLM_TREE}/tensorflow/*.c")
list(FILTER TFLM_SRCS EXCLUDE REGEX "_test\\.cc$|/debug_log\\.cc$")
add_library(nn_tflm STATIC ${TFLM_SRCS})
target_include_directories(nn_tflm SYSTEM PUBLIC
    "${TFLM_TREE}"
    "${TFLM_TREE}/third_party/flatbuffers/include"
    "${TFLM_TREE}/third_party/gemmlowp"
    "${TFLM_TREE}/third_party/ruy"
)
# "Include/arm_nnfunctions.h" of the cmsis_nn kernels: muRISCV-NN's CMSIS-NN
# compatible headers
target_include_directories(nn_tflm PUBLIC "${NN_ROOT}/Include/CMSIS/NN")
# As muRISCV-NN's Integration/tflm/CMakeLists.txt
target_compile_definitions(nn_tflm PUBLIC
    TF_LITE_STATIC_MEMORY
    TF_LITE_USE_GLOBAL_CMATH_FUNCTIONS
    TF_LITE_USE_GLOBAL_MAX
    TF_LITE_USE_GLOBAL_MIN
    CMSIS_NN
)
# No auto-vectorization of the framework: the vector code under test is
# muRISCV-NN's (RVV intrinsics). Auto-vectorized TFLM code (strided stores in
# AllocationInfoBuilder::InitializeAllocationInfo) trips an RTL assertion
# (fifo_v3 empty_read in the vector unit queue).
set(NN_CXX_FLAGS -std=c++17 -fno-exceptions -fno-rtti -fno-threadsafe-statics -fno-unwind-tables
    -fno-vectorize -fno-slp-vectorize)
target_compile_options(nn_tflm PRIVATE ${NN_FLAGS} ${NN_CXX_FLAGS} -w)
target_link_libraries(nn_tflm PUBLIC muriscvnn)

# ---- one program per model ------------------------------------------------
# Writes <out>: input sample <sample> of <src> as nn_input[] and
# its length as nn_input_len (rewritten only when it changes).
function(nn_tflm_extract_sample src model sample out)
    file(READ "${src}" text)
    # entry <sample> of the table <model>_input_data[] (the order of the references)
    if(NOT text MATCHES "${model}_input_data\\[\\] = {([^}]*)}")
        message(FATAL_ERROR "nn-tflm: no table ${model}_input_data[] in ${src}")
    endif()
    string(REGEX REPLACE "[ \t\r\n]" "" table "${CMAKE_MATCH_1}")
    string(REPLACE "," ";" table "${table}")
    list(GET table ${sample} name)
    string(FIND "${text}" "const uint8_t ${name}[] = {" start)
    if(start EQUAL -1)
        message(FATAL_ERROR "nn-tflm: ${name} not found in ${src}")
    endif()
    string(SUBSTRING "${text}" ${start} -1 rest)
    string(FIND "${rest}" "};" stop)
    math(EXPR stop "${stop} + 2")
    string(SUBSTRING "${rest}" 0 ${stop} array)
    string(REPLACE "const uint8_t ${name}[]" "extern const uint8_t nn_input[]" array "${array}")
    if(NOT text MATCHES "const size_t ${name}_len = ([0-9]+);")
        message(FATAL_ERROR "nn-tflm: ${name}_len not found in ${src}")
    endif()
    set(len "${CMAKE_MATCH_1}")
    file(WRITE "${out}.tmp"
        "// Generated by tflm/CMakeLists.txt: sample ${sample} of ${src}\n"
        "#include <cstddef>\n#include <cstdint>\n\n"
        "${array}\n\nextern const size_t nn_input_len = ${len};\n")
    file(COPY_FILE "${out}.tmp" "${out}" ONLY_IF_DIFFERENT)
    file(REMOVE "${out}.tmp")
endfunction()

foreach(model ${NN_TFLM_MODELS})
    nn_selected("${model}" sel)
    if(NOT sel)
        continue()
    endif()
    set(data "${NN_TFLM_DATA}/${model}/${model}_data")
    if(NOT EXISTS "${data}/${model}_model_data.cc")
        message(FATAL_ERROR "nn-tflm: no model data for ${model} in ${data}")
    endif()
    # Input sample NN_TFLM_SAMPLE of <model>_input_data.cc as nn_input[]
    # in <model>_input.cc (that file has all 25 behind one table, in C++
    # const arrays are internal: only extracting one keeps the ROM small)
    nn_tflm_extract_sample("${data}/${model}_input_data.cc" "${model}" "${NN_TFLM_SAMPLE}"
        "${CMAKE_CURRENT_BINARY_DIR}/${model}_input.cc")
    foreach(sim ${NN_SIMS})
        set(target "${model}_${sim}")
        add_executable(${target}
            "${CMAKE_CURRENT_SOURCE_DIR}/main.cpp"
            "${data}/${model}_model_data.cc"
            "${data}/${model}_model_settings.cc"
            "${CMAKE_CURRENT_BINARY_DIR}/${model}_input.cc"
            "${data}/${model}_output_data_ref.cc"
        )
        target_include_directories(${target} PRIVATE "${data}")
        target_compile_definitions(${target} PRIVATE
            "NN_MODEL_${model}"
            "NN_SAMPLE=${NN_TFLM_SAMPLE}"
            $<$<BOOL:${NN_TFLM_DUMP}>:NN_TFLM_DUMP>
            $<$<AND:$<BOOL:${NN_TFLM_DUMP}>,$<BOOL:${NN_TFLM_DUMP_BYTES}>>:NN_TFLM_DUMP_BYTES=${NN_TFLM_DUMP_BYTES}>
        )
        target_compile_options(${target} PRIVATE ${NN_FLAGS} ${NN_CXX_FLAGS})
        target_link_libraries(${target} PRIVATE nn_tflm)
        # Verilator: an inference takes minutes (vww: ~14M instructions)
        nn_link_program(${target} ${model} ${sim} nn-tflm 3600)
    endforeach()
    message(STATUS "nn-tflm: added ${model}")
endforeach()
