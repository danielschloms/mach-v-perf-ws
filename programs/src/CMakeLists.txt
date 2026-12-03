# Program suites under programs/src/. Each directory is an independent suite;
# the hardware configuration and simulator paths come from programs/CMakeLists.txt.

# Pure-ASM vector patterns for model calibration
add_subdirectory(simple-patterns)

# Embench-IoT (submodule embench-iot/embench-iot + local-scale-factor-1.patch)
add_subdirectory(embench-iot)

# muRISCV-NN: suites nn-kernels (kernel unit tests) and nn-tflm (int8 networks on TFLM)
add_subdirectory(muriscv-nn)

# Minimal reproducers of Vicuna2 RTL bugs (programs on nn_support and muRISCV-NN)
add_subdirectory(vicuna2_bugs)
