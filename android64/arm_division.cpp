#include <climits>
#include <cstdlib>

// The original ARM32 source calls this EABI helper by name. On AArch64,
// division compiles to native instructions and needs no ARM32 call bridge.
extern "C" int __aeabi_idiv(int numerator, int denominator) {
    if (denominator == 0) {
        std::abort();
    }
    if (numerator == INT_MIN && denominator == -1) {
        return INT_MIN;
    }
    return numerator / denominator;
}
