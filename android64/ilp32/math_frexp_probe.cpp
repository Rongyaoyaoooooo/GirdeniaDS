// Exercise the original algorithm without exposing its p32 output-pointer ABI
// as Android's libc frexp symbol.
extern "C" {
#define frexp sm64ds_test_original_frexp
#include "../../decomp/src/frexp.c"
#undef frexp
}
