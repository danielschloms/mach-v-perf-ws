/*
 * main() of a muRISCV-NN unit test: the test's own main() is compiled as
 * nn_test_main (-Dmain=nn_test_main) and runs inside the match region. The exit
 * code is Unity's number of failed tests.
 */

#include "nn_support.h"

int nn_test_main(void);

int main(void) {
  address_match_start();
  int const failures = nn_test_main();
  address_match_end();
  nn_flush();
  return failures;
}
