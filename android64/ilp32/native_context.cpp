#include <cstddef>
#include <cstdint>
#include <cstring>
#include <sys/mman.h>
#include <unistd.h>

extern "C" [[noreturn]] void sm64ds_platform_panic(std::uint32_t);
extern "C" void sm64ds_context_start();

namespace {
struct CpuState {
    std::uint64_t integer[12]; // x19..x30
    std::uint64_t floating[8]; // d8..d15
    std::uint64_t sp, fpcr, fpsr;
};
static_assert(offsetof(CpuState, sp) == 160 && sizeof(CpuState) == 184);
struct Slot {
    CpuState cpu;
    void *record;
    void *mapping;
    std::uint32_t irq;
    bool ready;
};
Slot slots[128];
Slot *active;
std::uint32_t irqBits;

Slot &lookup(void *record) {
    const auto address = reinterpret_cast<std::uintptr_t>(record);
    if (!address || address >= 0x100000000ULL) sm64ds_platform_panic(200);
    for (auto &slot : slots) if (slot.record == record) return slot;
    for (auto &slot : slots) if (!slot.record) { slot.record = record; return slot; }
    sm64ds_platform_panic(201);
}

void allocateStack(Slot &slot) {
    constexpr unsigned stride = 0x80000, usable = 0x40000;
    const long page = sysconf(_SC_PAGESIZE);
    const auto address = 0x40000000u + static_cast<unsigned>(&slot - slots) * stride;
    if (page <= 0 || 2 * page + usable > stride) sm64ds_platform_panic(202);
    if (!slot.mapping) {
        slot.mapping = mmap(reinterpret_cast<void *>(address), stride, PROT_NONE,
                            MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0);
        if (slot.mapping == MAP_FAILED) sm64ds_platform_panic(203);
        if (mprotect(static_cast<unsigned char *>(slot.mapping) + page, usable,
                     PROT_READ | PROT_WRITE)) sm64ds_platform_panic(204);
    }
    slot.cpu.sp = address + page + usable;
}
}

extern "C" std::uint32_t OS_DisableInterrupts() {
    const auto previous = irqBits & 0x80; irqBits |= 0x80; return previous;
}
extern "C" std::uint32_t OS_EnableInterrupts() {
    const auto previous = irqBits & 0x80; irqBits &= ~0x80u; return previous;
}
extern "C" std::uint32_t OS_RestoreInterrupts(std::uint32_t flags) {
    const auto previous = irqBits & 0x80; irqBits = (irqBits & ~0x80u) | (flags & 0x80); return previous;
}
extern "C" std::uint32_t OS_DisableInterrupts_IrqAndFiq() {
    const auto previous = irqBits; irqBits |= 0xc0; return previous;
}
extern "C" std::uint32_t OS_RestoreInterrupts_IrqAndFiq(std::uint32_t flags) {
    const auto previous = irqBits; irqBits = flags & 0xc0; return previous;
}
extern "C" std::uint32_t sm64ds_interrupt_state() { return irqBits; }
extern "C" std::uint32_t OS_GetProcMode() { return 0x1f; }

// The old register record remains available to the SDK's thread bookkeeping.
// Actual execution state and guarded 256 KiB AArch64 stacks belong to this HAL.
extern "C" void OS_InitContext(void *record, std::uint32_t entry, std::uint32_t stack) {
    Slot &slot = lookup(record);
    if (active == &slot) sm64ds_platform_panic(205);
    std::memset(&slot.cpu, 0, sizeof(slot.cpu));
    slot.ready = false;
    slot.irq = 0;
    auto *words = static_cast<std::uint32_t *>(record);
    std::memset(words, 0, 0x48);
    words[0] = 0x1f; words[14] = stack - 0x40;
    words[16] = entry + 4; words[17] = stack;
    allocateStack(slot);
}

extern "C" CpuState *sm64ds_context_save_slot(void *record) {
    Slot &slot = lookup(record);
    slot.irq = irqBits;
    slot.ready = true;
    active = &slot;
    return &slot.cpu;
}
extern "C" CpuState *sm64ds_context_load_slot(void *record) {
    Slot &slot = lookup(record);
    if (!slot.ready) {
        if (!slot.mapping) sm64ds_platform_panic(206);
        slot.cpu.integer[0] = reinterpret_cast<std::uintptr_t>(record);
        slot.cpu.integer[11] = reinterpret_cast<std::uintptr_t>(sm64ds_context_start);
        asm volatile("mrs %0, fpcr" : "=r"(slot.cpu.fpcr));
        asm volatile("mrs %0, fpsr" : "=r"(slot.cpu.fpsr));
        slot.ready = true;
    }
    irqBits = slot.irq;
    active = &slot;
    return &slot.cpu;
}
extern "C" [[noreturn]] void sm64ds_context_run_entry(void *record) {
    const auto *words = static_cast<const std::uint32_t *>(record);
    const std::uintptr_t entry = words[16] - 4;
    const std::uintptr_t argument = words[1], finish = words[15];
    if (!entry || !finish || (entry & 3) || (finish & 3)) sm64ds_platform_panic(207);
    reinterpret_cast<void (*)(void *)>(entry)(reinterpret_cast<void *>(argument));
    reinterpret_cast<void (*)()>(finish)();
    sm64ds_platform_panic(208);
}
