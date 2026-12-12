#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cerrno>
#include <fcntl.h>
#include <unistd.h>
#include <sys/stat.h>
#include "../build/ilp32/overlay-catalog.h"

namespace {
bool ready;
bool readExact(int file, void *destination, std::uint32_t size, std::uint32_t offset) {
    auto *bytes = static_cast<unsigned char *>(destination);
    for (std::uint32_t done = 0; done < size;) {
        const auto count = pread(file, bytes + done, size - done, offset + done);
        if (count < 0 && errno == EINTR) continue;
        if (count <= 0) return false;
        done += static_cast<std::uint32_t>(count);
    }
    return true;
}
std::uint32_t crcUpdate(std::uint32_t crc, const unsigned char *bytes, unsigned size) {
    while (size--) {
        crc ^= *bytes++;
        for (unsigned bit = 0; bit < 8; ++bit) crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1)));
    }
    return crc;
}
bool validate(int file) {
    unsigned char header[0x60];
    struct stat info {};
    if (fstat(file, &info) || info.st_size != 0x1000000 || !readExact(file, header, sizeof(header), 0)
        || std::memcmp(header + 12, "ASMC", 4) || header[30] != 0) return false;
    std::uint32_t fat[2], table[2];
    std::memcpy(fat, header + 0x48, sizeof(fat));
    std::memcpy(table, header + 0x50, sizeof(table));
    constexpr unsigned count = sizeof(overlayCatalog) / sizeof(overlayCatalog[0]);
    if (table[1] != count * 32 || table[0] > 0x1000000 - table[1]
        || fat[1] % 8 || fat[0] > 0x1000000 || fat[1] > 0x1000000 - fat[0]) return false;
    for (unsigned i = 0; i < count; ++i) {
        std::uint32_t words[8], range[2];
        const auto &entry = overlayCatalog[i];
        if (!readExact(file, words, 32, table[0] + i * 32)
            || std::memcmp(words, entry.metadata, 32) || words[6] >= fat[1] / 8
            || !readExact(file, range, 8, fat[0] + words[6] * 8)
            || range[0] > range[1] || range[1] > 0x1000000
            || range[1] - range[0] != entry.storedBytes) return false;
        // Include level and object banks inspected before a stage transition.
        // No cartridge code is mapped into executable memory.
        std::uint32_t crc = ~0u;
        unsigned char buffer[4096];
        for (unsigned offset = 0; offset < entry.storedBytes;) {
            unsigned amount = entry.storedBytes - offset;
            if (amount > sizeof(buffer)) amount = sizeof(buffer);
            if (!readExact(file, buffer, amount, range[0] + offset)) return false;
            crc = crcUpdate(crc, buffer, amount); offset += amount;
        }
        if (~crc != entry.crc32) return false;
    }
    return true;
}
}

bool sm64ds_native_overlays_open(const char *path) {
    if (ready) return false;
    const int file = open(path, O_RDONLY | O_CLOEXEC);
    if (file < 0) return false;
    ready = validate(file);
    close(file);
    return ready;
}
bool sm64ds_valid_overlay(std::uint32_t id) {
    return ready && id < sizeof(overlayCatalog) / sizeof(overlayCatalog[0]) && overlayCatalog[id].metadata[0] == id;
}
extern "C" std::uint32_t sm64ds_overlay_metadata(std::uint32_t id, std::uint32_t address) {
    if (!address || !sm64ds_valid_overlay(id)) return 0;
    std::memcpy(reinterpret_cast<void *>(static_cast<std::uintptr_t>(address)), overlayCatalog[id].metadata, 32);
    return 1;
}
extern "C" void sm64ds_overlay_event(std::uint32_t id, std::uint32_t action, std::uint32_t result) {
    std::fprintf(stderr, "native overlay %u: %s result=%u\n", id, action ? "unload" : "load", result);
}
