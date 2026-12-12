#pragma once

#include <cstdlib>
#include <ctime>

#define __forceinline inline __attribute__((always_inline))

inline void *_aligned_malloc(std::size_t size, std::size_t alignment) {
    void *memory = nullptr;
    return posix_memalign(&memory, alignment, size) == 0 ? memory : nullptr;
}

inline unsigned long long sm64ds_monotonic_counter() {
    timespec now{};
    clock_gettime(CLOCK_MONOTONIC, &now);
    return static_cast<unsigned long long>(now.tv_sec) * 1000000000ULL + now.tv_nsec;
}
