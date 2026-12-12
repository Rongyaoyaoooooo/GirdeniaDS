// Execute one IEEE double multiplication with the cartridge rounding mode,
// gradual underflow, no default-NaN mode and no hardware traps. The caller
// merges exceptions into the game's status word. Host FP state is restored.
#include <cstdint>
#include <cstring>
extern "C" std::uint64_t sm64ds_native_multiply64(std::uint64_t leftBits, std::uint64_t rightBits,
                                                 std::uint32_t rounding, std::uint32_t flagsAddress) {
    double left, right, product;
    std::memcpy(&left, &leftBits, 8); std::memcpy(&right, &rightBits, 8);
    std::uint64_t savedControl, savedStatus, status;
    const std::uint64_t control = rounding & 0xc00000u;
    asm volatile(
        "mrs %[oldControl], fpcr\n\t"
        "mrs %[oldStatus], fpsr\n\t"
        "msr fpcr, %[control]\n\t"
        "msr fpsr, xzr\n\t"
        "isb\n\t"
        "fmul %d[product], %d[left], %d[right]\n\t"
        "mrs %[status], fpsr\n\t"
        "msr fpcr, %[oldControl]\n\t"
        "msr fpsr, %[oldStatus]\n\t"
        "isb\n\t"
        : [product] "=&w" (product), [oldControl] "=&r" (savedControl),
          [oldStatus] "=&r" (savedStatus), [status] "=&r" (status)
        : [left] "w" (left), [right] "w" (right), [control] "r" (control)
        : "memory");
    *reinterpret_cast<std::uint32_t *>(static_cast<std::uintptr_t>(flagsAddress)) = status & 0x1f;
    std::uint64_t result;
    std::memcpy(&result, &product, 8);
    return result;
}
