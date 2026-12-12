#include <cstdint>
#include <cstring>
extern "C" [[noreturn]] void sm64ds_platform_panic(std::uint32_t);
extern "C" void GX_LoadBGPltt(const void *source, std::uint32_t offset, std::uint32_t size) {
    if (offset > 512 || size > 512 - offset) sm64ds_platform_panic(401);
    std::memcpy(reinterpret_cast<void *>(0x05000000u + offset), source, size);
}
extern "C" void GXS_LoadBGPltt(const void *source, std::uint32_t offset, std::uint32_t size) {
    if (offset > 512 || size > 512 - offset) sm64ds_platform_panic(402);
    std::memcpy(reinterpret_cast<void *>(0x05000400u + offset), source, size);
}
