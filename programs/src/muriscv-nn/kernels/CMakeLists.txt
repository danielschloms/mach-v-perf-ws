# Suite nn-kernels: muRISCV-NN's kernel unit tests (Tests/TestCases), one
# program per test file, named after the kernel (test_muriscv_nn_convolve_s8 ->
# convolve_s8). The test list is upstream's (Tests/TestCases/CMakeLists.txt).
# Unity's output goes into the nn_support buffer; the exit code is the number
# of failed test cases.
#
# NN_KERNELS_EXTRA: tests upstream leaves out, added by name (e.g.
# "convolve_1x1_s8_fast", which fails its own checks; convolve_fast_s16 no
# longer compiles). Not in runner.py's default list.
set(NN_KERNELS_EXTRA "" CACHE STRING "nn-kernels: additional tests (upstream disabled)")

set(NN_TESTS_DIR "${NN_ROOT}/Tests")

# Unity (unity/ submodule, the version muRISCV-NN fetches), configured by
# support/unity_config.h.
add_library(nn_unity STATIC "${CMAKE_CURRENT_SOURCE_DIR}/../unity/src/unity.c")
target_include_directories(nn_unity PUBLIC
    "${NN_SUPPORT}"                      # unity_config.h, before Tests/Utils
    "${CMAKE_CURRENT_SOURCE_DIR}/../unity/src"
    "${NN_TESTS_DIR}/TestData"
    "${NN_TESTS_DIR}/Utils"
)
target_compile_definitions(nn_unity PUBLIC UNITY_INCLUDE_CONFIG_H)
target_compile_options(nn_unity PRIVATE ${NN_FLAGS})

# Upstream's enabled tests: add_subdirectory(test_muriscv_nn_<kernel>) lines
file(STRINGS "${NN_TESTS_DIR}/TestCases/CMakeLists.txt" _lines REGEX "^add_subdirectory\\(test_")
set(NN_KERNEL_TESTS)
foreach(line ${_lines})
    string(REGEX REPLACE "^add_subdirectory\\((test_muriscv_nn_[a-z0-9_]+)\\).*" "\\1" dir "${line}")
    list(APPEND NN_KERNEL_TESTS "${dir}")
endforeach()

foreach(name ${NN_KERNELS_EXTRA})
    list(APPEND NN_KERNEL_TESTS "test_muriscv_nn_${name}")
endforeach()

foreach(dir ${NN_KERNEL_TESTS})
    string(REPLACE "test_muriscv_nn_" "" name "${dir}")
    nn_selected("${name}" sel)
    if(NOT sel)
        continue()
    endif()
    set(src "${NN_TESTS_DIR}/TestCases/${dir}/${dir}.c")
    foreach(sim ${NN_SIMS})
        set(target "${name}_${sim}")
        add_executable(${target} "${src}" "${NN_SUPPORT}/nn_test_main.c")
        target_compile_options(${target} PRIVATE ${NN_FLAGS})
        set_source_files_properties("${src}" TARGET_DIRECTORY ${target}
            PROPERTIES COMPILE_DEFINITIONS "main=nn_test_main")
        target_link_libraries(${target} PRIVATE nn_unity muriscvnn)
        nn_link_program(${target} ${name} ${sim} nn-kernels 600)
    endforeach()
    message(STATUS "nn-kernels: added ${name}")
endforeach()
