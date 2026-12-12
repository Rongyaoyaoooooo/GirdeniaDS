#include <cstdint>
#include <cstring>
#include <fcntl.h>
#include <unistd.h>
#include <cerrno>
#include <sys/stat.h>
namespace {
int cartridge = -1;
std::uint32_t tables[4];
constexpr std::uint32_t romBytes = 0x1000000;
bool readExact(int descriptor, void *destination, std::uint32_t position, std::uint32_t count) {
    auto *out = static_cast<unsigned char *>(destination);
    std::uint32_t done = 0;
    while (done < count) {
        auto amount = pread(descriptor, out + done, count - done, position + done);
        if (amount < 0 && errno == EINTR) continue;
        if (amount <= 0) return false;
        done += static_cast<std::uint32_t>(amount);
    }
    return true;
}
}
bool sm64ds_native_filesystem_open(const char *path) {
    if (cartridge >= 0 || !path) return false;
    int candidate = open(path, O_RDONLY | O_CLOEXEC);
    if (candidate < 0) return false;
    struct stat metadata{};
    unsigned char header[0x50];
    const bool headerValid = fstat(candidate, &metadata) == 0 && metadata.st_size == romBytes
        && readExact(candidate, header, 0, sizeof(header)) && std::memcmp(header + 12, "ASMC", 4) == 0;
    if (headerValid) std::memcpy(tables, header + 0x40, sizeof(tables));
    const bool tablesValid = headerValid && tables[0] && tables[2] && tables[3] % 8 == 0
        && tables[0] <= romBytes && tables[1] <= romBytes - tables[0]
        && tables[2] <= romBytes && tables[3] <= romBytes - tables[2];
    if (!tablesValid) { close(candidate); return false; }
    cartridge = candidate;
    return true;
}
extern "C" std::uint32_t sm64ds_fs_tables(std::uint32_t address) {
    if (cartridge < 0 || !address) return 0;
    std::memcpy(reinterpret_cast<void *>(static_cast<std::uintptr_t>(address)), tables, sizeof(tables));
    return 1;
}
extern "C" std::uint32_t sm64ds_fs_read(std::uint32_t position, std::uint32_t address, std::uint32_t count) {
    if (cartridge < 0 || position > romBytes || count > romBytes - position || (!address && count)) return 0;
    return readExact(cartridge, reinterpret_cast<void *>(static_cast<std::uintptr_t>(address)), position, count);
}
