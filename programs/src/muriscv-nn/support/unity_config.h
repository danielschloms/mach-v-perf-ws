/*
 * Unity configuration of the nn-kernels suite (found before muRISCV-NN's
 * Tests/Utils/unity_config.h): output goes into the nn_support buffer.
 */

#ifndef UNITY_CONFIG_H
#define UNITY_CONFIG_H

#include "nn_support.h"

#define UNITY_OUTPUT_CHAR(a) nn_putc(a)
#define UNITY_OUTPUT_FLUSH()

#endif /* UNITY_CONFIG_H */
