// Native replacements for the cartridge's hand-written soft-float entries.
// Address-named float callers deliberately pass/return integer IEEE bits;
// double callers have true C double signatures. Do not alias those two ABIs.
#include "types.h"
extern "C" {
extern u32 data_020aa3f4;
u64 sm64ds_native_multiply64(u64, u64, u32, u32);
[[noreturn]] void sm64ds_platform_panic(u32);
}
namespace {
static_assert(sizeof(float) == 4 && sizeof(double) == 8, "IEEE widths required");
u64 doubleBits(double value) { u64 bits; __builtin_memcpy(&bits, &value, 8); return bits; }
double asDouble(u64 bits) { double value; __builtin_memcpy(&value, &bits, 8); return value; }
void exceptionFlags(u32 flags) {
    // The initial native platform does not install MSL custom FP handlers.
    // An enabled handler must fail explicitly instead of silently continuing.
    if ((flags << 8) & data_020aa3f4) sm64ds_platform_panic(821);
    data_020aa3f4 |= flags;
}
bool nan32(u32 bits) { return (bits & 0x7fffffffu) > 0x7f800000u; }
bool nan64(u64 bits) { return (bits & 0x7fffffffffffffffull) > 0x7ff0000000000000ull; }
bool less32(u32 left, u32 right) {
    if (nan32(left) || nan32(right)) { exceptionFlags(1); return false; }
    const u32 a = left & 0x7fffffffu, b = right & 0x7fffffffu;
    if (!(a | b)) return false;
    if ((left ^ right) >> 31) return (left >> 31) != 0;
    return left >> 31 ? a > b : a < b;
}
bool less64(u64 left, u64 right) {
    if (nan64(left) || nan64(right)) { exceptionFlags(1); return false; }
    const u64 a = left & 0x7fffffffffffffffull, b = right & 0x7fffffffffffffffull;
    if (!(a | b)) return false;
    if ((left ^ right) >> 63) return (left >> 63) != 0;
    return left >> 63 ? a > b : a < b;
}
u32 integerToFloat(u32 magnitude, u32 sign) {
    if (!magnitude) return 0;
    const unsigned exponent = 31u - __builtin_clz(magnitude);
    if (exponent <= 23)
        return sign | ((exponent + 127u) << 23) | ((magnitude << (23 - exponent)) & 0x7fffffu);
    const unsigned shift = exponent - 23;
    u32 significand = magnitude >> shift;
    const u32 lost = magnitude & ((1u << shift) - 1);
    if (lost) {
        exceptionFlags(0x10);
        const unsigned mode = (data_020aa3f4 >> 22) & 3;
        const u32 halfway = 1u << (shift - 1);
        const bool roundUp = mode == 0 ? (lost > halfway || (lost == halfway && (significand & 1)))
                           : mode == 1 ? sign == 0 : mode == 2 ? sign != 0 : false;
        significand += roundUp;
    }
    // Addition intentionally carries a rounded 24-bit significand into the
    // exponent (e.g. INT_MAX rounds to +2^31 in round-to-nearest mode).
    return sign | (((exponent + 126u) << 23) + significand);
}
}
extern "C" s32 func_01ffa4bc(s32 value) {
    const u32 sign = (u32)value & 0x80000000u;
    const u32 magnitude = sign ? 0u - (u32)value : (u32)value;
    return (s32)integerToFloat(magnitude, sign);
}
extern "C" int func_01ff98f4(s32 left, s32 right) { return less32(left, right); }
extern "C" int func_01ff99a4(s32 left, s32 right) { return less32(right, left); }
extern "C" int func_01ff9e2c(double left, double right) { return less64(doubleBits(left), doubleBits(right)); }
extern "C" int _deq(double left, double right) {
    const u64 a = doubleBits(left), b = doubleBits(right);
    if (nan64(a) || nan64(b)) {
        if ((nan64(a) && !(a & 0x0008000000000000ull))
            || (nan64(b) && !(b & 0x0008000000000000ull))) exceptionFlags(1);
        return 0;
    }
    return a == b || !((a | b) & 0x7fffffffffffffffull);
}
extern "C" double func_01ff8708(double left, double right) {
    u32 flags = 0;
    const u64 bits = sm64ds_native_multiply64(doubleBits(left), doubleBits(right),
                                             data_020aa3f4 & 0xc00000u, (u32)&flags);
    exceptionFlags(flags);
    return asDouble(bits);
}
extern "C" double _dmul(double left, double right) { return func_01ff8708(left, right); }
extern "C" float _fflt(s32 value) {
    const u32 bits = (u32)func_01ffa4bc(value);
    float result; __builtin_memcpy(&result, &bits, 4); return result;
}
extern "C" u32 __ieee_status(u32 mask, u32 flags) {
    const u32 previous = data_020aa3f4;
    data_020aa3f4 = (previous & ~mask) ^ flags;
    return previous;
}
