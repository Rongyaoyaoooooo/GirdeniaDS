#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <sys/mman.h>
extern "C" void sm64ds_enter_low_stack(void (*)(void *), void *, void *);
extern "C" void sm64ds_scheduler_probe(void *);
bool sm64ds_native_assets_open(const char *, const char *);
struct SchedulerResult {
    std::uint32_t entered, steps, localChecks, workerStack, terminated, mainRestored, idReleased;
    std::uint32_t floatingTimesTwo;
    std::uint32_t heapReady, asyncStarted, asyncPending, synchronousNested, resourcesChecked, resourceBytes;
    std::uint32_t asyncDone, stackReleased, heapRestored;
    std::uint32_t assetsExpected, assetsVerified, assetsHeapPointers, fontPrimaryChecked, fontSecondaryChecked;
    std::uint32_t fontGlobalsReset, fileJobDone, fileJobHeapRestored;
    std::uint32_t rawPrefixChecked, rawFullReadChecked;
};
static SchedulerResult result;
extern "C" [[noreturn]] void sm64ds_platform_panic(std::uint32_t code) {
    std::fprintf(stderr, "Native scheduler failed: %u\n", code); std::abort();
}
extern "C" [[noreturn]] void OS_Terminate() { sm64ds_platform_panic(300); }
// This probe exercises startup font mode 0; entering a minigame-only branch is
// a failed test, rather than supplying fabricated minigame state.
extern "C" int Mg_GetWorkBuffer() { sm64ds_platform_panic(403); }
int main(int argc, char **argv) {
    if (argc != 3 || !sm64ds_native_assets_open(argv[1], argv[2])) return 3;
    if (mmap(reinterpret_cast<void *>(0x20000000), 0x400000, PROT_READ | PROT_WRITE,
             MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0) == MAP_FAILED) return 2;
    if (mmap(reinterpret_cast<void *>(0x30000000), 0x1000000, PROT_READ | PROT_WRITE,
             MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0) == MAP_FAILED) return 2;
    constexpr std::uintptr_t regions[] = {0x04000000u, 0x05000000u, 0x06000000u};
    for (std::uintptr_t region : regions) {
        const unsigned bytes = region == 0x06000000u ? 0x900000 : 0x4000;
        if (mmap(reinterpret_cast<void *>(region), bytes, PROT_READ | PROT_WRITE,
                 MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0) == MAP_FAILED) return 2;
    }
    sm64ds_enter_low_stack(sm64ds_scheduler_probe, &result, reinterpret_cast<void *>(0x20400000));
    const bool passed = result.entered == 1 && result.steps == 4 && result.localChecks == 4
        && result.workerStack >= 0x40000000 && result.workerStack < 0x44000000
        && result.terminated && result.mainRestored && result.idReleased && result.floatingTimesTwo == 63
        && result.heapReady && result.asyncStarted && result.asyncPending && result.synchronousNested
        && result.resourcesChecked == 3 && result.resourceBytes == 12288
        && result.asyncDone && result.stackReleased && result.heapRestored
        && result.assetsExpected == 2428 && result.assetsVerified == 2428 && result.assetsHeapPointers == 2428
        && result.fontPrimaryChecked && result.fontSecondaryChecked && result.fontGlobalsReset
        && result.fileJobDone && result.fileJobHeapRestored && result.rawPrefixChecked && result.rawFullReadChecked;
    std::printf("{\"arm64_native\":true,\"original_sdk_scheduler\":true,\"entered\":%u,"
                "\"suspend_resume_cycles\":%u,\"stack_local_checks\":%u,\"worker_stack\":%u,"
                "\"thread_terminated\":%u,\"main_thread_restored\":%u,\"thread_id_released\":%u,"
                "\"floating_times_two\":%u,\"heap_ready\":%u,\"async_started\":%u,"
                "\"async_pending_before_resume\":%u,\"nested_job_ran_synchronously\":%u,"
                "\"boot_resources_checked\":%u,\"boot_resource_bytes\":%u,\"async_done\":%u,"
                "\"sdk_stack_released\":%u,\"heap_restored\":%u,\"file_handles_expected\":%u,"
                "\"file_crc_checks\":%u,\"file_heap_pointer_checks\":%u,\"primary_font_checked\":%u,"
                "\"secondary_font_checked\":%u,\"font_state_reset\":%u,\"file_job_done\":%u,"
                "\"file_job_heap_restored\":%u,\"raw_prefix_read_checked\":%u,\"raw_full_read_checked\":%u,"
                "\"passed\":%s}\n", result.entered, result.steps,
                result.localChecks, result.workerStack, result.terminated, result.mainRestored,
                result.idReleased, result.floatingTimesTwo, result.heapReady, result.asyncStarted,
                result.asyncPending, result.synchronousNested, result.resourcesChecked, result.resourceBytes,
                result.asyncDone, result.stackReleased, result.heapRestored,
                result.assetsExpected, result.assetsVerified, result.assetsHeapPointers,
                result.fontPrimaryChecked, result.fontSecondaryChecked, result.fontGlobalsReset,
                result.fileJobDone, result.fileJobHeapRestored,
                result.rawPrefixChecked, result.rawFullReadChecked, passed ? "true" : "false");
    return passed ? 0 : 1;
}
