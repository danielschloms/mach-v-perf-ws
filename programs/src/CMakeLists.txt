# Program suites under programs/src/. Each directory is an independent suite;
# the hardware configuration and simulator paths come from programs/CMakeLists.txt.

# Pure-ASM vector patterns for model calibration
add_subdirectory(simple-patterns)

# Embench-IoT (submodule embench-iot/embench-iot + local-scale-factor-1.patch)
add_subdirectory(embench-iot)
