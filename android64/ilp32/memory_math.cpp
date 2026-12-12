// Portable counterparts of cartridge ARM assembly primitives. These execute
// directly as AArch64 and retain the SDK's fixed-width argument contracts.
#include "types.h"
#include "nitro/mi/memory.h"

extern "C" void sm64ds_platform_panic(u32 code);

extern "C" {
s32 func_01ffaa34(s64 dividend, s64 divisor) {
    if (!divisor) { sm64ds_platform_panic(13); return 0; }
    if ((u64)dividend == 0x8000000000000000ULL && divisor == -1) return 0;
    return (s32)(dividend / divisor);
}
void MTX_RotZ43_(s32 *out, s32 sine, s32 cosine) {
    const s32 matrix[12] = {cosine, sine, 0, -sine, cosine, 0, 0, 0, 4096, 0, 0, 0};
    for (u32 i = 0; i < 12; ++i) out[i] = matrix[i];
}
s32 __aeabi_idiv(s32 dividend, s32 divisor) {
    if (!divisor) { sm64ds_platform_panic(12); return 0; }
    if ((u32)dividend == 0x80000000u && divisor == -1) return dividend;
    return dividend / divisor;
}
__attribute__((weak)) int abs(int value) { return value < 0 ? -value : value; }
u32 MI_SwapWord(u32 value, volatile u32 *destination) {
    return __atomic_exchange_n(destination, value, __ATOMIC_SEQ_CST);
}
void MIi_CpuClear16(u16 value, void *destination, u32 size) {
    auto *out = static_cast<u16 *>(destination);
    for (u32 i = 0; i < size; i += 2) *out++ = value;
}
void MIi_CpuCopy16(const void *source, void *destination, u32 size) {
    const auto *in = static_cast<const u16 *>(source);
    auto *out = static_cast<u16 *>(destination);
    for (u32 i = 0; i < size; i += 2) *out++ = *in++;
}
void MIi_CpuClear32(u32 value, void *destination, u32 size) {
    auto *out = static_cast<u32 *>(destination);
    for (u32 i = 0; i < size; i += 4) *out++ = value;
}
void MIi_CpuCopy32(const void *source, void *destination, u32 size) {
    const auto *in = static_cast<const u32 *>(source);
    auto *out = static_cast<u32 *>(destination);
    for (u32 i = 0; i < size; i += 4) *out++ = *in++;
}
void MIi_CpuClearFast(u32 value, void *destination, u32 size) {
    MIi_CpuClear32(value, destination, size);
}
void MIi_CpuCopyFast(const void *source, void *destination, u32 size) {
    MIi_CpuCopy32(source, destination, size);
}
static void copyTwelveByteGroups(const void *source, void *destination, u32 bytes) {
    const auto *in = static_cast<const u32 *>(source);
    // MI_Copy36B is also the SDK's 3x3 FIFO sender. Volatile stores let the
    // native MMIO pass dispatch the advancing port mirrors in that case.
    auto *out = static_cast<volatile u32 *>(destination);
    while (bytes >= 12) {
        u32 a = in[0], b = in[1], c = in[2];
        out[0] = a; out[1] = b; out[2] = c;
        in += 3; out += 3; bytes -= 12;
    }
    if (bytes) {
        u32 a = in[0], b = in[1];
        out[0] = a; out[1] = b;
    }
}
void MI_Copy32B(const void *source, void *destination) { copyTwelveByteGroups(source, destination, 32); }
void MI_Copy36B(const void *source, void *destination) { copyTwelveByteGroups(source, destination, 36); }
void MI_Copy48B(const void *source, void *destination) { copyTwelveByteGroups(source, destination, 48); }
void MI_CpuFill8(void *destination, u8 value, u32 size) {
    auto *out = static_cast<u8 *>(destination);
    for (u32 i = 0; i < size; ++i) out[i] = value;
}
void MI_CpuCopy8(const void *source, void *destination, u32 size) {
    auto *out = static_cast<u8 *>(destination);
    const auto *in = static_cast<const u8 *>(source);
    for (u32 i = 0; i < size; ++i) out[i] = in[i];
}
void DecompressLZ16(const void *source, void *destination) {
    const auto *in = static_cast<const u8 *>(source);
    auto *out = static_cast<u8 *>(destination);
    const u32 size = ((u32)in[1]) | ((u32)in[2] << 8) | ((u32)in[3] << 16);
    if (in[0] != 0x10) sm64ds_platform_panic(1);
    in += 4;
    u32 written = 0;
    while (written < size) {
        u32 bits = *in++;
        for (unsigned bit = 0; bit < 8 && written < size; ++bit, bits <<= 1) {
            if (bits & 0x80) {
                const u32 a = *in++, b = *in++;
                u32 count = (a >> 4) + 3;
                const u32 distance = ((a & 15) << 8) + b + 1;
                if (distance > written) sm64ds_platform_panic(2);
                if (count > size - written) count = size - written;
                while (count--) { out[written] = out[written - distance]; ++written; }
            } else {
                out[written++] = *in++;
            }
        }
    }
}
void MTX_Identity33_(s32 *matrix) {
    for (unsigned i = 0; i < 9; ++i) matrix[i] = (i % 4 == 0) ? 4096 : 0;
}
void MTX_Identity43_(s32 *matrix) {
    MTX_Identity33_(matrix);
    matrix[9] = matrix[10] = matrix[11] = 0;
}
void MTX_Identity44_(s32 *matrix) {
    for (unsigned i = 0; i < 16; ++i) matrix[i] = (i % 5 == 0) ? 4096 : 0;
}
void MTX_Copy33To44_(const s32 *source, s32 *destination) {
    for (unsigned row = 0; row < 3; ++row) {
        const s32 a = source[row * 3], b = source[row * 3 + 1], c = source[row * 3 + 2];
        destination[row * 4] = a; destination[row * 4 + 1] = b;
        destination[row * 4 + 2] = c; destination[row * 4 + 3] = 0;
    }
    destination[12] = destination[13] = destination[14] = 0;
    destination[15] = 4096;
}
void MTX_RotY33_(s32 *matrix, s32 sine, s32 cosine) {
    for (unsigned i = 0; i < 9; ++i) matrix[i] = 0;
    matrix[0] = matrix[8] = cosine; matrix[4] = 4096;
    matrix[2] = -sine; matrix[6] = sine;
}
void MTX_RotZ33_(s32 *matrix, s32 sine, s32 cosine) {
    for (unsigned i = 0; i < 9; ++i) matrix[i] = 0;
    matrix[0] = matrix[4] = cosine; matrix[8] = 4096;
    matrix[1] = sine; matrix[3] = -sine;
}
void MTX_RotX43_(s32 *matrix, s32 sine, s32 cosine) {
    for (unsigned i = 0; i < 12; ++i) matrix[i] = 0;
    matrix[0] = 4096; matrix[4] = matrix[8] = cosine;
    matrix[5] = sine; matrix[7] = -sine;
}
void MTX_RotY43_(s32 *matrix, s32 sine, s32 cosine) {
    MTX_RotY33_(matrix, sine, cosine);
    matrix[9] = matrix[10] = matrix[11] = 0;
}
void MTX_Scale43_(s32 *matrix, s32 x, s32 y, s32 z) {
    for (unsigned i = 0; i < 12; ++i) matrix[i] = 0;
    matrix[0] = x; matrix[4] = y; matrix[8] = z;
}
}
