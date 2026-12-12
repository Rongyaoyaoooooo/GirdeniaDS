// Preserve physical VRAM bank contents across the game's CPU/texture aliases.
// The original SDK still chooses every allocation and performs each upload.
#include "ntr/mmio.h"
#include <cstdint>
#include <cstring>
namespace {
struct Bank { std::uint32_t size, lcdc, reg; };
constexpr Bank banks[] = {{0x20000,0x06800000,0x04000240},{0x20000,0x06820000,0x04000241},
    {0x20000,0x06840000,0x04000242},{0x20000,0x06860000,0x04000243},
    {0x10000,0x06880000,0x04000244},{0x4000,0x06890000,0x04000245},
    {0x4000,0x06894000,0x04000246},{0x8000,0x06898000,0x04000248},
    {0x4000,0x068a0000,0x04000249}};
alignas(64) unsigned char storage[9][0x20000];
std::uint32_t home(unsigned bank, unsigned control) {
    if (!(control & 0x80)) return 0;
    const auto mode = control & 7, offset = (control >> 3) & 3;
    if (!mode) return banks[bank].lcdc;
    if (bank < 4) {
        if (mode == 1) return 0x06000000 + offset * 0x20000;
        if (mode == 2 && bank < 2) return 0x06400000 + (offset & 1) * 0x20000;
        if (mode == 3) return 0x06800000 + offset * 0x20000;
        if (mode == 4 && bank == 2) return 0x06200000;
        if (mode == 4 && bank == 3) return 0x06600000;
        return 0;
    }
    if (bank == 4) {
        if (mode == 1) return 0x06000000;
        if (mode == 2) return 0x06400000;
        if (mode == 3 || mode == 4) return 0x06880000;
    }
    if (bank == 5 || bank == 6) {
        const unsigned slot = ((offset & 1) + ((offset & 2) << 1)) * 0x4000;
        if (mode == 1) return 0x06000000 + slot;
        if (mode == 2) return 0x06400000 + slot;
        if (mode == 3) return 0x06880000 + slot;
        if (mode == 4) return 0x06880000 + (offset & 1) * 0x4000;
        if (mode == 5) return 0x06890000;
    }
    if (bank == 7) {
        if (mode == 1) return 0x06200000;
        if (mode == 2) return 0x06898000;
    }
    if (bank == 8) {
        if (mode == 1) return 0x06208000;
        if (mode == 2) return 0x06600000;
        if (mode == 3) return 0x068a0000;
    }
    return 0;
}
void change(unsigned bank, unsigned value) {
    const auto previous = static_cast<unsigned>(ntr::io_read(banks[bank].reg, 1));
    if (previous == value) return;
    const auto from = home(bank, previous), to = home(bank, value);
    if (from) std::memcpy(storage[bank], reinterpret_cast<const void *>(static_cast<std::uintptr_t>(from)), banks[bank].size);
    ntr::io_write(banks[bank].reg, value, 1);
    if (to) std::memcpy(reinterpret_cast<void *>(static_cast<std::uintptr_t>(to)), storage[bank], banks[bank].size);
}
}
extern "C" bool sm64ds_native_vram_write(std::uint32_t address, std::uint64_t value, std::uint32_t width) {
    if (address < 0x04000240 || address + width > 0x0400024a) return false;
    for (unsigned i = 0; i < width; ++i) {
        bool matched = false;
        for (unsigned bank = 0; bank < 9; ++bank) if (address + i == banks[bank].reg) {
            change(bank, (value >> (i * 8)) & 255); matched = true; break;
        }
        if (!matched) ntr::io_write(address+i, (value >> (i*8)) & 255, 1);
    }
    return true;
}
