#include "types.h"
#include "../build/math-runtime/math-fixtures.h"
extern "C" {
u32 data_020aa3f4;
s32 func_01ffa4bc(s32);
int func_01ff98f4(s32, s32);
int func_01ff99a4(s32, s32);
int func_01ff9e2c(double, double);
int _deq(double, double);
double func_01ff8708(double, double);
double sm64ds_test_original_frexp(double, int *);
u32 __ieee_status(u32, u32);
}
static double floating(u64 bits) { double value; __builtin_memcpy(&value, &bits, 8); return value; }
static u64 binary(double value) { u64 bits; __builtin_memcpy(&bits, &value, 8); return bits; }
extern "C" void sm64ds_math_runtime_probe(void *context) {
    auto *result = static_cast<u32 *>(context);
    for (const auto &test : convertCases) {
        data_020aa3f4 = test.mode << 22;
        if ((u32)func_01ffa4bc(test.value) == test.result && data_020aa3f4 == ((test.mode << 22) | test.flags)) ++result[0];
        else if (!result[6]) result[6] = result[0] + 1;
    }
    for (const auto &test : compare32Cases) {
        data_020aa3f4 = 0;
        bool ok = func_01ff98f4(test.left, test.right) == test.less && data_020aa3f4 == test.flags;
        data_020aa3f4 = 0;
        ok &= func_01ff99a4(test.left, test.right) == test.greater && data_020aa3f4 == test.flags;
        result[1] += ok;
    }
    for (const auto &test : compare64Cases) {
        data_020aa3f4 = 0;
        bool ok = func_01ff9e2c(floating(test.left), floating(test.right)) == test.less && data_020aa3f4 == test.lessFlags;
        data_020aa3f4 = 0;
        ok &= _deq(floating(test.left), floating(test.right)) == test.equal && data_020aa3f4 == test.equalFlags;
        result[2] += ok;
    }
    for (const auto &test : multiplyCases) {
        data_020aa3f4 = test.mode << 22;
        const u64 answer = binary(func_01ff8708(floating(test.left), floating(test.right)));
        const bool same = test.nan ? (answer & 0x7fffffffffffffffull) > 0x7ff0000000000000ull : answer == test.result;
        const bool ok = same && data_020aa3f4 == ((test.mode << 22) | test.flags);
        result[3] += ok;
        if (!ok && !result[7]) result[7] = result[3] + 1;
    }
    for (const auto &test : frexpCases) {
        data_020aa3f4 = 0;
        int exponent = 123;
        result[4] += binary(sm64ds_test_original_frexp(floating(test.value), &exponent)) == test.result && exponent == test.exponent;
    }
    data_020aa3f4 = 0x800010;
    result[5] = __ieee_status(0xc00000, 0x400000) == 0x800010 && data_020aa3f4 == 0x400010;
}
