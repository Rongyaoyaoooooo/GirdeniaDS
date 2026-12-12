#include "ntr/mmio.h"
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <sys/mman.h>
extern "C" void sm64ds_enter_low_stack(void (*)(void *), void *, void *);
extern "C" void sm64ds_boot_job_probe(void *);
bool sm64ds_native_filesystem_open(const char *);
bool sm64ds_native_overlays_open(const char *);
bool sm64ds_native_audio_open(const char *);
extern "C" [[noreturn]] void sm64ds_platform_panic(std::uint32_t code) {
    std::fprintf(stderr, "BOOT job failed: %u\n", code); std::abort();
}
extern "C" [[noreturn]] void OS_Terminate() { sm64ds_platform_panic(300); }
// The standalone startup component does not activate the minigame module.
// A font mode that needs its work area is a component failure, never fake RAM.
extern "C" int Mg_GetWorkBuffer() { sm64ds_platform_panic(403); }
struct Result {
    std::uint32_t jobStarted, pending, completed, resumes, fileCount, fileIdsMatched, cacheReleased;
    std::uint32_t stackReleased, mainRestored, watchdogRestored, moduleZeroUnloaded, moduleOneLoaded;
    std::uint32_t primaryFont, secondaryFont, audio[10];
};
static Result result;
int main(int argc, char **argv) {
    if (argc != 2 || !ntr::io_init() || !sm64ds_native_filesystem_open(argv[1])
        || !sm64ds_native_overlays_open(argv[1]) || !sm64ds_native_audio_open(argv[1])) return 2;
    if (mmap(reinterpret_cast<void *>(0x20000000), 0x400000, PROT_READ | PROT_WRITE,
             MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0) == MAP_FAILED) return 2;
    if (mmap(reinterpret_cast<void *>(0x30000000), 0x1000000, PROT_READ | PROT_WRITE,
             MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0) == MAP_FAILED) return 2;
    sm64ds_enter_low_stack(sm64ds_boot_job_probe, &result, reinterpret_cast<void *>(0x20400000));
    const bool passed = result.jobStarted && result.pending && result.completed && result.fileCount == 2058
        && result.fileIdsMatched == 2058 && result.cacheReleased && result.stackReleased && result.mainRestored
        && result.watchdogRestored && result.moduleZeroUnloaded && result.moduleOneLoaded == 1
        && result.primaryFont && result.secondaryFont && result.audio[0] && !result.audio[1]
        && result.audio[2] == 0 && result.audio[3] == 0x20;
    std::printf("{\"passed\":%s,\"original_boot_job\":true,\"title_entered\":false,"
        "\"started\":%u,\"pending\":%u,\"completed\":%u,\"resumes\":%u,\"file_count\":%u,"
        "\"file_ids_matched\":%u,\"cache_released\":%u,\"stack_released\":%u,\"main_restored\":%u,"
        "\"watchdog_restored\":%u,\"overlay_0_unloaded\":%u,\"overlay_1_loaded\":%u,"
        "\"primary_font\":%u,\"secondary_font\":%u,\"audio_group\":%u,\"audio_bank\":%u,\"audio_playing\":%u}\n",
        passed ? "true" : "false", result.jobStarted, result.pending, result.completed, result.resumes,
        result.fileCount, result.fileIdsMatched, result.cacheReleased, result.stackReleased, result.mainRestored,
        result.watchdogRestored, result.moduleZeroUnloaded, result.moduleOneLoaded,
        result.primaryFont, result.secondaryFont, result.audio[2], result.audio[3], result.audio[1]);
    return passed ? 0 : 1;
}
