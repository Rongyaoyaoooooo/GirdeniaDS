#include "ntr/mmio.h"
#include "ntr/ppu.h"
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <csetjmp>
#include <sys/mman.h>
extern "C" void sm64ds_enter_low_stack(void (*)(void *), void *, void *);
extern "C" void sm64ds_boot_graphics_probe(void *);
static std::jmp_buf boundary;
static std::uint32_t observed[5];
extern "C" [[noreturn]] void sm64ds_platform_panic(std::uint32_t code) {
    std::fprintf(stderr, "BOOT graphics component failed: %u\n", code); std::abort();
}
extern "C" void sm64ds_boot_graphics_boundary(std::uint32_t group, std::uint32_t id,
        std::uint32_t timer, std::uint32_t mainLayers, std::uint32_t subLayers) {
    observed[0] = group; observed[1] = id; observed[2] = timer;
    observed[3] = mainLayers; observed[4] = subLayers;
    std::longjmp(boundary, 1);
}
// CPU transfer mode must not accidentally enter a hardware DMA branch.
extern "C" void MI_DmaCopy32(unsigned, const void *, void *, unsigned) { sm64ds_platform_panic(604); }
extern "C" void MI_DmaCopy16(unsigned, const void *, void *, unsigned) { sm64ds_platform_panic(605); }
extern "C" void MI_DmaCopy32Async(unsigned, const void *, void *, unsigned, void (*)(void *), void *) { sm64ds_platform_panic(606); }
int main(int argc, char **argv) {
    if (argc != 4 || !ntr::io_init()) return 2;
    if (mmap(reinterpret_cast<void *>(0x20000000), 0x400000, PROT_READ | PROT_WRITE,
             MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0) == MAP_FAILED) return 2;
    if (setjmp(boundary) == 0)
        sm64ds_enter_low_stack(sm64ds_boot_graphics_probe, nullptr, reinterpret_cast<void *>(0x20400000));
    ntr::Framebuffer top{};
    ntr::SubFramebuffer bottom{};
    ntr::ppu_scanout(ntr::ENGINE_A, top);
    ntr::ppu_scanout_sub(bottom);
    const bool saved = ntr::ppu_write_bmp(argv[1], top) && ntr::ppu_write_bmp_sub(argv[2], bottom);
    FILE *dump = std::fopen(argv[3], "wb");
    if (!dump) return 2;
    // Register state, palettes, main/sub VRAM: compared with independent ROM
    // decompression and an independent tile renderer by the verifier.
    std::fwrite(reinterpret_cast<void *>(0x04000000), 1, 0x2000, dump);
    std::fwrite(reinterpret_cast<void *>(0x05000000), 1, 0x800, dump);
    std::fwrite(reinterpret_cast<void *>(0x06000000), 1, 0x20000, dump);
    std::fwrite(reinterpret_cast<void *>(0x06200000), 1, 0x20000, dump);
    std::fclose(dump);
    bool passed = saved && observed[0] == 4 && observed[1] == 0 && observed[2] == 60
        && observed[3] == 1 && observed[4] == 4;
    std::printf("{\"passed\":%s,\"original_boot_graphics_boundary\":true,"
        "\"boot_scene_completed\":false,\"title_entered\":false,\"main_layers\":%u,\"sub_layers\":%u}\n",
        passed ? "true" : "false", observed[3], observed[4]);
    return passed ? 0 : 1;
}
