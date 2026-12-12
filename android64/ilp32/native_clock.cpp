#include <cstdint>
#include <ctime>
#include <cerrno>
extern "C" [[noreturn]] void sm64ds_platform_panic(std::uint32_t);
extern "C" std::uint64_t sm64ds_clock_ticks() {
    timespec now{};
    if (clock_gettime(CLOCK_MONOTONIC, &now)) sm64ds_platform_panic(710);
    // Nitro's system clock is 33,513,982 Hz; its OS tick prescaler is 64.
    // Split whole seconds to avoid a nanosecond product overflowing u64.
    constexpr std::uint64_t frequency = 33513982;
    return static_cast<std::uint64_t>(now.tv_sec) * frequency / 64
        + (static_cast<std::uint64_t>(now.tv_sec) * frequency % 64 * 1000000000ULL
           + static_cast<std::uint64_t>(now.tv_nsec) * frequency) / 64000000000ULL;
}
extern "C" void OS_SpinWait(std::uint32_t cycles) {
    // This is a minimum-duration wait, not an instruction-count emulation.
    const auto ns = (static_cast<std::uint64_t>(cycles) * 1000000000ULL + 67027963) / 67027964;
    timespec duration{static_cast<time_t>(ns / 1000000000ULL), static_cast<long>(ns % 1000000000ULL)};
    while (nanosleep(&duration, &duration) && errno == EINTR) {}
}
