/*
 * One int8 inference of a TFLM model (suite nn-tflm), on Mach-V and on the
 * Vicuna2 RTL. Adapted from muRISCV-NN's Integration/tflm/<model>/main.cpp:
 * a single input sample, and the inference alone in the match region.
 *
 * Compile definitions (tflm/CMakeLists.txt): NN_MODEL_<model> and NN_SAMPLE,
 * the index of the input sample; tflm/CMakeLists.txt extracts that sample into
 * <model>_input.cc (nn_input, nn_input_len).
 */

#include <cmath>
#include <cstdarg>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>

#include "nn_support.h"
#include "tensorflow/lite/micro/micro_interpreter.h"
#include "tensorflow/lite/micro/micro_log.h"
#include "tensorflow/lite/micro/micro_mutable_op_resolver.h"

#if defined(NN_MODEL_aww)
#include "aww_model_data.h"
#include "aww_model_settings.h"
#include "aww_output_data_ref.h"
#define MODEL_DATA aww_model_data
#define LABEL_CNT aww_model_label_cnt
#define OUTPUT_REF aww_output_data_ref
#elif defined(NN_MODEL_ic)
#include "ic_model_data.h"
#include "ic_model_settings.h"
#include "ic_output_data_ref.h"
#define MODEL_DATA ic_model_data
#define LABEL_CNT ic_model_label_cnt
#define OUTPUT_REF ic_output_data_ref
#elif defined(NN_MODEL_vww)
#include "vww_model_data.h"
#include "vww_model_settings.h"
#include "vww_output_data_ref.h"
#define MODEL_DATA vww_model_data
#define LABEL_CNT vww_model_label_cnt
#define OUTPUT_REF vww_output_data_ref
#elif defined(NN_MODEL_toy)
#include "toy_model_data.h"
#include "toy_output_data_ref.h"
#define MODEL_DATA toy_model_data
#define OUTPUT_REF toy_output_data_ref
#else
#error "NN_MODEL_<aww|ic|toy|vww> not defined"
#endif

// The input sample (<model>_input.cc)
extern const uint8_t nn_input[];
extern const size_t nn_input_len;

namespace {

constexpr size_t tensor_arena_size = 256 * 1024;
alignas(16) uint8_t tensor_arena[tensor_arena_size];

auto add_ops(tflite::MicroMutableOpResolver<7> &r) -> void {
#if defined(NN_MODEL_toy)
  r.AddFullyConnected();
#else
  r.AddFullyConnected();
  r.AddConv2D();
  r.AddAveragePool2D();
  r.AddReshape();
  r.AddSoftmax();
#if defined(NN_MODEL_ic)
  r.AddAdd();
#else
  r.AddDepthwiseConv2D();
#endif
#endif
}

auto set_input(TfLiteTensor *input) -> void {
#if defined(NN_MODEL_ic)
  // The ic samples are uint8 images: shift to int8 (as upstream)
  for (size_t j = 0; j < nn_input_len; j++) {
    input->data.int8[j] = static_cast<int8_t>(nn_input[j] + 128);
  }
#else
  std::memcpy(input->data.int8, nn_input, nn_input_len);
#endif
}

auto check_output(TfLiteTensor const *output) -> bool {
  // The whole output tensor: compares Mach-V, the RTL and other references
  // beyond the top-1 result
  nn_puts("output:");
  for (size_t j = 0; j < static_cast<size_t>(output->bytes); j++) {
    nn_printf(" %d", output->data.int8[j]);
  }
  nn_puts("\n");
#if defined(NN_MODEL_toy)
  // Autoencoder: mean squared reconstruction error against the reference
  uint32_t sum = 0;
  for (size_t j = 0; j < nn_input_len; j++) {
    int32_t const d = static_cast<int8_t>(nn_input[j]) - output->data.int8[j];
    sum += static_cast<uint32_t>(d * d);
  }
  sum /= nn_input_len;
  int32_t const diff = std::abs(static_cast<int32_t>(sum - OUTPUT_REF[NN_SAMPLE]));
  nn_printf("sample %d: mse %u, ref %u\n", NN_SAMPLE, static_cast<unsigned>(sum),
            static_cast<unsigned>(OUTPUT_REF[NN_SAMPLE]));
  return diff <= 1;
#else
  size_t top = 0;
  for (size_t j = 0; j < LABEL_CNT; j++) {
    if (output->data.int8[j] > output->data.int8[top]) {
      top = j;
    }
  }
  nn_printf("sample %d: top-1 %u, ref %u\n", NN_SAMPLE, static_cast<unsigned>(top),
            static_cast<unsigned>(OUTPUT_REF[NN_SAMPLE]));
  return top == OUTPUT_REF[NN_SAMPLE];
#endif
}

auto run() -> int {
  tflite::Model const *model = tflite::GetModel(MODEL_DATA);
  static tflite::MicroMutableOpResolver<7> resolver;
  add_ops(resolver);
  tflite::MicroInterpreter interpreter(model, resolver, tensor_arena, tensor_arena_size);
  if (interpreter.AllocateTensors() != kTfLiteOk) {
    nn_puts("ERROR: AllocateTensors()\n");
    return 1;
  }
  nn_printf("arena used: %u bytes\n", static_cast<unsigned>(interpreter.arena_used_bytes()));
  set_input(interpreter.input(0));

  address_match_start();
  TfLiteStatus const status = interpreter.Invoke();
  address_match_end();

  if (status != kTfLiteOk) {
    nn_puts("ERROR: Invoke()\n");
    return 1;
  }
  return check_output(interpreter.output(0)) ? 0 : 1;
}

} // namespace

// TFLM's logging (MicroPrintf) into the nn_support buffer
extern "C" void DebugLog(char const *format, va_list args) {
  char line[256];
  vsnprintf(line, sizeof line, format, args);
  nn_puts(line);
}

extern "C" auto DebugVsnprintf(char *buffer, size_t buf_size, char const *format, va_list vlist) -> int {
  return vsnprintf(buffer, buf_size, format, vlist);
}

auto main() -> int {
  int const ret = run();
  nn_puts(ret == 0 ? "Test Success!\n" : "Test Failed!\n");
  nn_flush();
  return ret;
}
