#include "ntr/mmio.h"
#include <cstdint>
#include <cstdlib>
#include <cstdio>
extern "C" [[noreturn]] void sm64ds_platform_panic(std::uint32_t);
extern "C" std::uint64_t sm64ds_mmio_read(std::uint32_t, std::uint32_t);
extern "C" void sm64ds_mmio_write(std::uint32_t, std::uint64_t, std::uint32_t);
extern "C" bool sm64ds_native_vram_write(std::uint32_t, std::uint64_t, std::uint32_t);

namespace {
bool isRegister(std::uint32_t address) {
    return (address >= 0x04000000 && address < 0x04002000) || address == 0x04100000;
}
std::uint32_t dmaPending;
void runDma(std::uint32_t channel, std::uint32_t control) {
    if (!(control & 0x80000000u)) return;
    // Native memory and FIFO submissions complete synchronously. Other DS
    // trigger modes require their event source and must never report success.
    if ((control >> 27) & 7) sm64ds_platform_panic(770);
    const std::uint32_t port = 0x040000b0 + channel * 12;
    auto source = static_cast<std::uint32_t>(ntr::io_read(port, 4));
    auto target = static_cast<std::uint32_t>(ntr::io_read(port + 4, 4));
    const unsigned width = control & (1u << 26) ? 4 : 2;
    unsigned count = control & 0x1fffff;
    if (!count) count = 0x200000;
    const unsigned smode = (control >> 23) & 3, dmode = (control >> 21) & 3;
    if (smode == 3 || (source & (width-1)) || (target & (width-1))) sm64ds_platform_panic(771);
    for (unsigned i = 0; i < count; ++i) {
        const auto value = sm64ds_mmio_read(source, width);
        sm64ds_mmio_write(target, value, width);
        if (smode != 2) source += smode == 1 ? -width : width;
        if (dmode != 2) target += dmode == 1 ? -width : width;
    }
    ntr::io_write(port + 8, control & ~0x80000000u, 4);
    if (control & 0x40000000u) dmaPending |= 1u << channel;
}
}
extern "C" std::uint32_t sm64ds_dma_take_pending() {
    const auto pending = dmaPending; dmaPending = 0; return pending;
}
extern "C" std::uint64_t sm64ds_mmio_read(std::uint32_t address, std::uint32_t width) {
    if (isRegister(address)) {
        static std::uint32_t last, repeats;
        if (last == address) ++repeats; else { last = address; repeats = 0; }
        const auto result = ntr::io_read(address, width);
        if (repeats == 100000) std::fprintf(stderr, "[wait] IO %08x width %u value %llx caller %p\n", address, width,
            static_cast<unsigned long long>(result), __builtin_return_address(0));
        return result;
    }
    const auto p = static_cast<std::uintptr_t>(address);
    switch (width) {
    case 1: return *reinterpret_cast<volatile std::uint8_t *>(p);
    case 2: return *reinterpret_cast<volatile std::uint16_t *>(p);
    case 4: return *reinterpret_cast<volatile std::uint32_t *>(p);
    case 8: return *reinterpret_cast<volatile std::uint64_t *>(p);
    default: std::abort();
    }
}
extern "C" void sm64ds_mmio_write(std::uint32_t address, std::uint64_t value, std::uint32_t width) {
    if (sm64ds_native_vram_write(address, value, width)) return;
    if (width == 4 && address >= 0x040000b8 && address <= 0x040000dc
        && (address - 0x040000b8) % 12 == 0) {
        ntr::io_write(address, value, width);
        runDma((address - 0x040000b8) / 12, value);
        return;
    }
    if (address >= 0x04000400 && address < 0x04000440) {
        ntr::io_write(0x04000400, value & 0xffffffffu, 4);
        if (width == 8) ntr::io_write(0x04000400, value >> 32, 4);
        return;
    }
    if (isRegister(address)) { ntr::io_write(address, value, width); return; }
    const auto p = static_cast<std::uintptr_t>(address);
    switch (width) {
    case 1: *reinterpret_cast<volatile std::uint8_t *>(p) = value; break;
    case 2: *reinterpret_cast<volatile std::uint16_t *>(p) = value; break;
    case 4: *reinterpret_cast<volatile std::uint32_t *>(p) = value; break;
    case 8: *reinterpret_cast<volatile std::uint64_t *>(p) = value; break;
    default: std::abort();
    }
}
