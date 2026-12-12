#include <cstdint>
#include <cstdio>
#include <sys/mman.h>
#include <unistd.h>

extern "C" void sm64ds_enter_low_stack(void (*)(void *), void *, void *);
extern "C" void sm64ds_core_probe(void *);
extern "C" std::uint32_t sm64ds_probe_constructor_count();
extern "C" std::uint32_t __start_sm64ds_init32[], __stop_sm64ds_init32[];

struct CoreProbeResult {
    std::uint32_t beforeInit, constructorCalls, stackAddress, pointerBytes;
    std::uint32_t objectBytes, virtualCalls, interpolation, returnedToHost;
    std::uint32_t heapAddress, recursiveCalls;
    std::uint32_t memberPointerBytes, memberPointerChecks;
};
static CoreProbeResult result;
static std::uint8_t *heap;
static unsigned heapUsed;
static unsigned initCount;
constexpr std::uintptr_t stackBase = 0x20000000;
constexpr unsigned stackBytes = 4 * 1024 * 1024;
constexpr std::uintptr_t heapBase = 0x30000000;
constexpr unsigned heapBytes = 1024 * 1024;

extern "C" std::uint32_t sm64ds_host_check_pointer(const void *p, std::uint32_t expected) {
    const auto address = reinterpret_cast<std::uintptr_t>(p);
    const bool valid = (address >= stackBase && address + 4 <= stackBase + stackBytes)
        || (address >= heapBase && address + 4 <= heapBase + heapBytes);
    return valid && *static_cast<const std::uint32_t *>(p) == expected;
}

extern "C" void *sm64ds_host_low_allocate(std::uint32_t bytes) {
    if (bytes > heapBytes - heapUsed) return nullptr;
    void *allocation = heap + heapUsed;
    heapUsed += (bytes + 15u) & ~15u;
    return allocation;
}

static void initialize(void *) {
    for (auto entry = __start_sm64ds_init32; entry != __stop_sm64ds_init32; ++entry) {
        auto function = reinterpret_cast<void (*)()>(static_cast<std::uintptr_t>(*entry));
        function();
        ++initCount;
    }
}

static void *mapLow(std::uintptr_t address, unsigned bytes, int protection) {
    void *mapped = mmap(reinterpret_cast<void *>(address), bytes, protection,
                       MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);
    if (mapped == MAP_FAILED || reinterpret_cast<std::uintptr_t>(mapped) != address) {
        std::perror("map low game memory");
        return nullptr;
    }
    return mapped;
}

int main() {
    const long page = sysconf(_SC_PAGESIZE);
    if (page <= 0 || !mapLow(stackBase, stackBytes, PROT_READ | PROT_WRITE)) return 2;
    heap = static_cast<std::uint8_t *>(mapLow(heapBase, heapBytes, PROT_READ | PROT_WRITE));
    if (!heap || mprotect(reinterpret_cast<void *>(stackBase), page, PROT_NONE)) return 2;
    void *stackTop = reinterpret_cast<void *>(stackBase + stackBytes);
    result.beforeInit = sm64ds_probe_constructor_count();
    sm64ds_enter_low_stack(initialize, nullptr, stackTop);
    sm64ds_enter_low_stack(sm64ds_core_probe, &result, stackTop);
    const bool passed = result.beforeInit == 0 && initCount == 1
        && result.constructorCalls == 1 && result.pointerBytes == 4 && result.objectBytes == 12
        && result.virtualCalls == 32 && result.interpolation == 4096 && result.returnedToHost == 2
        && result.recursiveCalls == 64 && result.stackAddress >= stackBase
        && result.stackAddress < stackBase + stackBytes && result.heapAddress == heapBase
        && result.memberPointerBytes == 8 && result.memberPointerChecks == 5;
    std::printf("{\"arm64_native\":true,\"before_init\":%u,\"initializer_entries\":%u,"
                "\"constructor_calls\":%u,\"game_pointer_bytes\":%u,\"fader_bytes\":%u,"
                "\"stack_address\":%u,\"heap_address\":%u,\"virtual_calls\":%u,"
                "\"original_fader_interpolation\":%u,\"host_pointer_checks\":%u,"
                "\"recursive_calls\":%u,\"member_pointer_bytes\":%u,\"member_pointer_checks\":%u,\"passed\":%s}\n",
                result.beforeInit, initCount, result.constructorCalls, result.pointerBytes,
                result.objectBytes, result.stackAddress, result.heapAddress, result.virtualCalls,
                result.interpolation, result.returnedToHost, result.recursiveCalls,
                result.memberPointerBytes, result.memberPointerChecks,
                passed ? "true" : "false");
    return passed ? 0 : 1;
}
