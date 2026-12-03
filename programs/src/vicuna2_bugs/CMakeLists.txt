# Suite vicuna2-bugs: minimal reproducers of functional bugs in the Vicuna2
# RTL, found while tracing the nn-tflm desyncs (README.md). One program per
# <name>.c (plus <name>.S when present), for Mach-V and the RTL. Each program
# prints its results through nn_support and returns the number of wrong
# results, so the ctest of the RTL variant fails while the bug exists and the
# Mach-V variant passes.
#
# Built with the muriscv-nn setup (nn_support, muriscvnn, nn_link_program,
# NN_FLAGS): needs the muriscv-nn directory configured.
#
#   ctest --test-dir programs/build -R vicuna2-bugs --output-on-failure

option(VICUNA2_BUGS "Build the Vicuna2 RTL bug reproducers" ON)
if(NOT VICUNA2_BUGS)
    return()
endif()
if(NOT TARGET muriscvnn OR NOT COMMAND nn_link_program)
    message(STATUS "vicuna2-bugs: skipped (needs the muriscv-nn setup)")
    return()
endif()

set(VICUNA2_BUGS_PROGRAMS
    war_vmacc_vle                 # WAR: vle8 overwrites a vmacc source
    kernel_mat_mul_core_1x_s8     #   ... in the kernel (nn-tflm aww, vww)
    mask_logical                  # vmset.m/vmnot.m write vl - 4 mask bits
    mask_logical_avgpool          #   ... in avgpool_s8's rounding
    kernel_avgpool_s8             #   ... in the kernel (nn-tflm ic)
    vsm_assert                    # vsm.v aborts the RTL (fifo_v3 assertion)
)

foreach(name ${VICUNA2_BUGS_PROGRAMS})
    set(srcs "${CMAKE_CURRENT_SOURCE_DIR}/${name}.c")
    if(EXISTS "${CMAKE_CURRENT_SOURCE_DIR}/${name}.S")
        list(APPEND srcs "${CMAKE_CURRENT_SOURCE_DIR}/${name}.S")
    endif()
    foreach(sim ${NN_SIMS})
        set(target "${name}_${sim}")
        add_executable(${target} ${srcs})
        # As nn-tflm: no auto-vectorization of the drivers (the vector code
        # under test is the .S file or the muRISCV-NN kernel)
        target_compile_options(${target} PRIVATE ${NN_FLAGS} -fno-vectorize -fno-slp-vectorize)
        target_link_libraries(${target} PRIVATE muriscvnn)
        nn_link_program(${target} ${name} ${sim} vicuna2-bugs 300)
    endforeach()
endforeach()
message(STATUS "vicuna2-bugs: ${VICUNA2_BUGS_PROGRAMS}")
