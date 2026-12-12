// Native Android file IO. Only fixed-width values cross into the game ABI.
#include <algorithm>
#include <cerrno>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <fstream>
#include <sstream>
#include <string>
#include <sys/stat.h>
#include <unistd.h>
#include <vector>

namespace {
struct Entry { std::uint32_t handle, offset, stored, decoded, lz77, crc; std::string path; };
std::vector<Entry> entries;
int romFile = -1;
const Entry *find(std::uint32_t handle) {
    auto found = std::lower_bound(entries.begin(), entries.end(), handle,
                                 [](const Entry &e, std::uint32_t value) { return e.handle < value; });
    return found != entries.end() && found->handle == handle ? &*found : nullptr;
}
bool number(const std::string &input, std::uint32_t &output) {
    if (input.empty() || input.find_first_not_of("0123456789") != std::string::npos) return false;
    char *end;
    const auto value = std::strtoull(input.c_str(), &end, 10);
    if (*end || value > 0xffffffffULL) return false;
    output = static_cast<std::uint32_t>(value); return true;
}
}

bool sm64ds_native_assets_open(const char *rom, const char *index) {
    if (romFile >= 0 || !entries.empty()) return false;
    int descriptor = open(rom, O_RDONLY | O_CLOEXEC);
    struct stat info{};
    char gameCode[4];
    if (descriptor < 0 || fstat(descriptor, &info) || info.st_size != 0x1000000
            || pread(descriptor, gameCode, 4, 12) != 4 || std::memcmp(gameCode, "ASMC", 4)) {
        if (descriptor >= 0) close(descriptor); return false;
    }
    std::ifstream stream(index);
    std::string line;
    if (!std::getline(stream, line) || line != "# ASMC SHA256 55f60590bb25add692b9865178f8da0a58b5810d36afcce84165ca26295c1319"
            || !std::getline(stream, line) || line != "handle\trom_offset\tstored_bytes\tdecoded_bytes\tlz77\tcrc32\tpath") {
        close(descriptor); return false;
    }
    std::vector<Entry> candidate;
    while (std::getline(stream, line)) {
        std::istringstream row(line);
        std::string columns[7];
        for (unsigned i = 0; i < 6; ++i) if (!std::getline(row, columns[i], '\t')) { close(descriptor); return false; }
        if (!std::getline(row, columns[6])) { close(descriptor); return false; }
        Entry entry{};
        if (!number(columns[0], entry.handle) || !number(columns[1], entry.offset)
                || !number(columns[2], entry.stored) || !number(columns[3], entry.decoded)
                || !number(columns[4], entry.lz77) || !number(columns[5], entry.crc)
                || entry.handle > 0xffff || entry.offset > 0x1000000 || entry.stored > 0x1000000 - entry.offset
                || entry.decoded > 0xffffff || entry.lz77 > 1
                || (!candidate.empty() && entry.handle <= candidate.back().handle)) {
            close(descriptor); return false;
        }
        entry.path = columns[6]; candidate.push_back(std::move(entry));
    }
    if (!stream.eof() || candidate.size() != 2428) { close(descriptor); return false; }
    entries.swap(candidate); romFile = descriptor;
    return true;
}
extern "C" std::uint32_t sm64ds_asset_count() { return static_cast<std::uint32_t>(entries.size()); }
extern "C" std::uint32_t sm64ds_asset_handle_at(std::uint32_t index) {
    return index < entries.size() ? entries[index].handle : 0xffffffffu;
}
extern "C" std::uint32_t sm64ds_asset_metadata(std::uint32_t handle, std::uint32_t outputAddress) {
    const Entry *entry = find(handle);
    if (!entry || !outputAddress) return 0;
    auto *output = reinterpret_cast<std::uint32_t *>(static_cast<std::uintptr_t>(outputAddress));
    output[0] = entry->stored; output[1] = entry->decoded; output[2] = entry->lz77; output[3] = entry->crc;
    return 1;
}
extern "C" std::uint32_t sm64ds_asset_read(std::uint32_t handle, std::uint32_t destinationAddress,
                                          std::uint32_t capacity) {
    const Entry *entry = find(handle);
    if (!entry || !destinationAddress || capacity < entry->stored) return 0;
    auto *destination = reinterpret_cast<unsigned char *>(static_cast<std::uintptr_t>(destinationAddress));
    std::uint32_t position = 0;
    while (position < entry->stored) {
        ssize_t amount = pread(romFile, destination + position, entry->stored - position, entry->offset + position);
        if (amount < 0 && errno == EINTR) continue;
        if (amount <= 0) return 0;
        position += static_cast<std::uint32_t>(amount);
    }
    return 1;
}
extern "C" std::uint32_t sm64ds_asset_read_prefix(std::uint32_t handle, std::uint32_t destinationAddress,
                                                 std::uint32_t capacity) {
    const Entry *entry = find(handle);
    if (!entry || !destinationAddress) return 0xffffffffu;
    const std::uint32_t count = std::min(capacity, entry->stored);
    auto *destination = reinterpret_cast<unsigned char *>(static_cast<std::uintptr_t>(destinationAddress));
    std::uint32_t position = 0;
    while (position < count) {
        const ssize_t amount = pread(romFile, destination + position, count - position, entry->offset + position);
        if (amount < 0 && errno == EINTR) continue;
        if (amount <= 0) return 0xffffffffu;
        position += static_cast<std::uint32_t>(amount);
    }
    return count;
}
