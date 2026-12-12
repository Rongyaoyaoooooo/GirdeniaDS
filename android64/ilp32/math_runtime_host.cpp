#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <sys/mman.h>
extern "C" void sm64ds_enter_low_stack(void (*)(void *), void *, void *);
extern "C" void sm64ds_math_runtime_probe(void *);
extern "C" [[noreturn]] void sm64ds_platform_panic(std::uint32_t code) {
    std::fprintf(stderr, "Native math contract failed: %u\n", code); std::abort();
}
static std::uint32_t result[8];
int main() {
    if (mmap(reinterpret_cast<void *>(0x20000000), 0x400000, PROT_READ | PROT_WRITE,
             MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0) == MAP_FAILED) return 2;
    std::uint64_t oldControl, oldStatus, control, status;
    const std::uint64_t testControl = 0x3c00000, testStatus = 0x1f;
    asm volatile("mrs %0, fpcr\n\tmrs %1, fpsr" : "=r"(oldControl), "=r"(oldStatus));
    asm volatile("msr fpcr, %0\n\tmsr fpsr, %1\n\tisb" :: "r"(testControl), "r"(testStatus) : "memory");
    sm64ds_enter_low_stack(sm64ds_math_runtime_probe, result, reinterpret_cast<void *>(0x20400000));
    asm volatile("mrs %0, fpcr\n\tmrs %1, fpsr" : "=r"(control), "=r"(status));
    asm volatile("msr fpcr, %0\n\tmsr fpsr, %1\n\tisb" :: "r"(oldControl), "r"(oldStatus) : "memory");
    const bool restored = control == testControl && status == testStatus;
    const bool passed = result[0] == 1064 && result[1] == 196 && result[2] == 196 && result[3] == 44
        && result[4] == 12 && result[5] && restored && !result[6] && !result[7];
    std::printf("{\"conversion_cases\":%u,\"float_compare_pairs\":%u,\"double_compare_pairs\":%u,"
                "\"multiply_cases\":%u,\"original_frexp_cases\":%u,\"status_word_checked\":%u,"
                "\"host_fp_state_restored\":%s,\"first_conversion_failure\":%u,\"first_multiply_failure\":%u,\"passed\":%s}\n",
                result[0], result[1], result[2], result[3], result[4], result[5], restored ? "true" : "false",
                result[6], result[7], passed ? "true" : "false");
    return passed ? 0 : 1;
}
