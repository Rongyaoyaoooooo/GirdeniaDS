// arm64_32 uses 4-byte guards. Android's libc++abi writes the thread id at
// byte 4 of an 8-byte guard. Use a separate aligned slot for its bookkeeping.
#include <cstdint>
#include <cstdlib>
extern "C" {
extern char __court_guards_start[], __court_guards_end[];
int __real___cxa_guard_acquire(void*);
void __real___cxa_guard_release(void*);
void __real___cxa_guard_abort(void*);
static void* slot(void *guard) {
    static std::uint64_t slots[4096];
    const auto address = reinterpret_cast<std::uintptr_t>(guard);
    const auto lo = reinterpret_cast<std::uintptr_t>(__court_guards_start);
    const auto hi = reinterpret_cast<std::uintptr_t>(__court_guards_end);
    if (address < lo || address >= hi) return guard;
    if ((address-lo)%4 || (address-lo)/4 >= 4096) std::abort();
    return slots + (address-lo)/4;
}
int __wrap___cxa_guard_acquire(void *guard) {
    return __real___cxa_guard_acquire(slot(guard));
}
void __wrap___cxa_guard_release(void *guard) {
    auto *s=slot(guard);
    if (s!=guard) __atomic_store_n(static_cast<unsigned char*>(guard),1,__ATOMIC_RELEASE);
    __real___cxa_guard_release(s);
}
void __wrap___cxa_guard_abort(void *guard) {
    __real___cxa_guard_abort(slot(guard));
}
}
