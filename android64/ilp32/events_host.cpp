#include "ntr/mmio.h"
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <sys/mman.h>
extern "C" void sm64ds_enter_low_stack(void (*)(void *), void *, void *);
extern "C" void sm64ds_events_probe(void *);
extern "C" [[noreturn]] void sm64ds_platform_panic(std::uint32_t code) {
    std::fprintf(stderr, "Event backend failure %u\n", code); std::abort();
}
extern "C" [[noreturn]] void OS_Terminate() { sm64ds_platform_panic(300); }
struct Result { std::uint32_t sequence, cancelled, deferred, delivered, repeat, masks, tick; };
static Result result;
extern "C" { std::uint32_t data_020a4b68; }
int main() {
    if (!ntr::io_init()) return 2;
    if (mmap(reinterpret_cast<void *>(0x20000000), 0x400000, PROT_READ | PROT_WRITE,
             MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0) == MAP_FAILED) return 2;
    sm64ds_enter_low_stack(sm64ds_events_probe, &result, reinterpret_cast<void *>(0x20400000));
    const bool passed = result.sequence == 0x123 && result.cancelled && result.deferred
        && result.delivered == 2 && result.repeat && result.masks && result.tick >= 15624 && result.tick < 524000;
    std::printf("{\"passed\":%s,\"original_sdk_alarm_queue\":true,\"sequence\":%u,\"cancelled\":%u,"
        "\"deferred_while_irq_disabled\":%u,\"delivered\":%u,\"rearmed\":%u,\"irq_fiq_masks\":%u,"
        "\"elapsed_ticks\":%u}\n", passed ? "true" : "false", result.sequence, result.cancelled,
        result.deferred, result.delivered, result.repeat, result.masks, result.tick);
    return passed ? 0 : 1;
}
