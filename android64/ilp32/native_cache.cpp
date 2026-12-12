#include <atomic>
#include <cstdint>
extern "C" {
// The native renderer shares coherent process memory with the game. Publishing
// buffers needs a memory barrier, without privileged DS cache instructions.
void DC_FlushAll() { std::atomic_thread_fence(std::memory_order_seq_cst); }
void DC_StoreAll() { DC_FlushAll(); }
void DC_FlushRange(const void *, std::uint32_t) { DC_FlushAll(); }
void DC_StoreRange(const void *, std::uint32_t) { DC_FlushAll(); }
void DC_InvalidateRange(const void *, std::uint32_t) { DC_FlushAll(); }
void DC_WaitWriteBufferEmpty() { DC_FlushAll(); }
void IC_InvalidateRange(void *address, std::uint32_t bytes) {
    auto *begin = static_cast<char *>(address);
    __builtin___clear_cache(begin, begin + bytes);
}
}
