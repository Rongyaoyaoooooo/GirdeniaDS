#include "ntr/mmio.h"
#include "ntr/gx.h"
#include "ntr/ppu.h"
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <sys/mman.h>
extern "C" void sm64ds_enter_low_stack(void (*)(void *), void *, void *);
extern "C" void sm64ds_graphics_probe(void *);
struct GraphicsResult {
    std::int32_t division, squareRoot, signedDivision, signedRemainder;
    std::uint32_t gxInitialized, faderFinished, faderInterpolation, brightnessRegister;
    std::uint32_t matrixChecks;
};
static GraphicsResult result;
extern "C" [[noreturn]] void sm64ds_platform_panic(std::uint32_t code) {
    std::fprintf(stderr, "Native graphics failed: %u\n", code); std::abort();
}
// This component run explicitly configures the SDK's CPU-transfer mode. It
// fails if initialization unexpectedly enters the untested DMA branch.
extern "C" void MI_DmaFill32(unsigned, void *, unsigned, unsigned) { sm64ds_platform_panic(501); }
extern "C" void MI_DmaFill32Async(unsigned, void *, unsigned, unsigned, void (*)(void *), void *) { sm64ds_platform_panic(502); }
int main(int argc, char **argv) {
    if (argc != 2 || !ntr::io_init()) return 2;
    if (mmap(reinterpret_cast<void *>(0x20000000), 0x400000, PROT_READ | PROT_WRITE,
             MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0) == MAP_FAILED) return 2;
    ntr::gx_reset();
    sm64ds_enter_low_stack(sm64ds_graphics_probe, &result, reinterpret_cast<void *>(0x20400000));
    const auto polygons = ntr::gx_polygon_count();
    ntr::Framebuffer frame{};
    ntr::gx_render(frame);
    unsigned red = 0, outside = 0;
    for (int y = 0; y < 192; ++y)
        for (int x = 0; x < 256; ++x) {
            const auto pixel = frame.px[y][x];
            if (((pixel >> 16) & 255) > 200 && (pixel & 0xffff) < 0x1010) {
                ++red;
                outside += x < 112 || x >= 176 || y < 48 || y >= 144;
            }
        }
    const bool saved = ntr::ppu_write_bmp(argv[1], frame);
    const bool passed = result.division == 12288 && result.squareRoot == 12288
        && result.signedDivision == -5 && result.signedRemainder == -2
        && result.gxInitialized && result.faderFinished && result.faderInterpolation == 4096
        && (result.brightnessRegister & 0x801f) == 0x8010 && result.matrixChecks == 3
        // The transformed vertices are (112,144), (176,144), (144,48):
        // area 3072 px, allowing one scanline's boundary rounding.
        && polygons == 1 && red >= 2976 && red <= 3168 && outside == 0 && saved;
    std::printf("{\"arm64_native\":true,\"original_sdk_gx_init\":%u,\"fx_div\":%d,\"fx_sqrt\":%d,"
                "\"signed_div\":%d,\"signed_remainder\":%d,\"original_fader_completed\":%u,"
                "\"brightness_register\":%u,\"matrix_checks\":%u,\"native_triangles\":%zu,\"red_pixels\":%u,\"passed\":%s}\n",
                result.gxInitialized, result.division, result.squareRoot, result.signedDivision,
                result.signedRemainder, result.faderFinished, result.brightnessRegister, result.matrixChecks,
                polygons, red, passed ? "true" : "false");
    return passed ? 0 : 1;
}
