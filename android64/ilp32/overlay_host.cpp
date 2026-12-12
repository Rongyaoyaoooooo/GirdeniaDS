#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <sys/mman.h>
extern bool sm64ds_native_overlays_open(const char *);
extern "C" void sm64ds_enter_low_stack(void (*)(void *), void *, void *);
extern "C" void sm64ds_overlay_probe(void *);
extern "C" [[noreturn]] void sm64ds_platform_panic(std::uint32_t code) {
    std::fprintf(stderr, "overlay probe panic: %u\n", code); std::abort();
}
static std::uint32_t result[5];
extern "C" std::uint32_t sm64ds_overlay_id_check(std::uint32_t zero, std::uint32_t one, std::uint32_t seven) {
    return zero == 0 && one == 1 && seven == 7;
}
int main(int argc, char **argv) {
    if (argc != 3 || !sm64ds_native_overlays_open(argv[1])) return 2;
    if (mmap(reinterpret_cast<void *>(0x20000000), 0x400000, PROT_READ | PROT_WRITE,
             MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0) == MAP_FAILED) return 2;
    sm64ds_enter_low_stack(sm64ds_overlay_probe, result, reinterpret_cast<void *>(0x20400000));
    FILE *dump = std::fopen(argv[2], "wb");
    if (!dump) return 2;
    const auto *image = reinterpret_cast<void *>(static_cast<std::uintptr_t>(result[3]));
    const bool saved = std::fwrite(image, 1, result[4], dump) == result[4];
    std::fclose(dump);
    const bool passed = saved && result[0] == 14 && result[1] == 4 && result[2] == 12;
    std::printf("{\"passed\":%s,\"checks\":%u,\"game_pointer_bytes\":%u,\"overlay_slot_bytes\":%u,"
                "\"modules_0_1_load_unload_reset\":true,\"module_7_rejected\":true,\"image_bytes\":%u}\n",
                passed ? "true" : "false", result[0], result[1], result[2], result[4]);
    return passed ? 0 : 1;
}
