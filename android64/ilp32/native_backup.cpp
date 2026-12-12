// A private 8 KiB save file backs the ASMC 64-kbit EEPROM. Never resize an
// existing file: an unexpected save format must be diagnosed by the caller.
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fcntl.h>
#include <unistd.h>
#include <cerrno>
#include <mutex>
#include <string>
#include <sys/file.h>
#include <sys/stat.h>
namespace {
constexpr std::uint32_t capacity = 8192;
int device = -1;
std::mutex guard;
bool transfer(int fd, std::uint32_t offset, void *memory, std::uint32_t length, bool writing) {
    auto *bytes = static_cast<unsigned char *>(memory);
    while (length) {
        const ssize_t count = writing ? pwrite(fd, bytes, length, offset) : pread(fd, bytes, length, offset);
        if (count < 0 && errno == EINTR) continue;
        if (count <= 0) return false;
        bytes += count; offset += count; length -= count;
    }
    return true;
}
bool flush(int fd) {
    int result;
    do { result = fsync(fd); } while (result && errno == EINTR);
    return result == 0;
}
bool validRange(std::uint32_t offset, std::uint32_t address, std::uint32_t length) {
    return offset <= capacity && length <= capacity - offset
        && (!length || (address && static_cast<std::uint64_t>(address) + length <= 0x100000000ULL));
}
}
bool sm64ds_native_backup_open(const char *path) {
    std::lock_guard<std::mutex> lock(guard);
    if (device >= 0 || !path || !*path) return false;
    bool created = true;
    int fd = open(path, O_RDWR | O_CREAT | O_EXCL | O_CLOEXEC | O_NOFOLLOW, 0600);
    if (fd < 0 && errno == EEXIST) {
        created = false;
        fd = open(path, O_RDWR | O_CLOEXEC | O_NOFOLLOW);
    }
    if (fd < 0) return false;
    struct stat stat;
    bool valid = fstat(fd, &stat) == 0 && S_ISREG(stat.st_mode)
        && (created ? stat.st_size == 0 : stat.st_size == capacity)
        && flock(fd, LOCK_EX | LOCK_NB) == 0;
    if (valid && created) {
        unsigned char erased[capacity];
        std::memset(erased, 0xff, sizeof erased);
        valid = transfer(fd, 0, erased, capacity, true) && flush(fd);
        // Persist the new directory entry as well as the erased contents.
        if (valid) {
            const std::string name(path);
            const auto slash = name.find_last_of('/');
            const std::string parent = slash == std::string::npos ? "." : slash == 0 ? "/" : name.substr(0, slash);
            const int directory = open(parent.c_str(), O_RDONLY | O_DIRECTORY | O_CLOEXEC);
            valid = directory >= 0 && flush(directory);
            if (directory >= 0) close(directory);
        }
    }
    if (!valid) { close(fd); return false; }
    device = fd;
    return true;
}
void sm64ds_native_backup_close() {
    std::lock_guard<std::mutex> lock(guard);
    if (device >= 0) { close(device); device = -1; }
}
extern "C" std::uint32_t sm64ds_native_backup_ready() {
    std::lock_guard<std::mutex> lock(guard);
    return device >= 0;
}
extern "C" std::uint32_t sm64ds_native_backup_read(std::uint32_t offset, std::uint32_t address, std::uint32_t length) {
    std::lock_guard<std::mutex> lock(guard);
    if (device < 0 || !validRange(offset, address, length)) return 0;
    return transfer(device, offset, reinterpret_cast<void *>(static_cast<std::uintptr_t>(address)), length, false);
}
extern "C" std::uint32_t sm64ds_native_backup_write(std::uint32_t offset, std::uint32_t address, std::uint32_t length) {
    std::lock_guard<std::mutex> lock(guard);
    if (device < 0 || !validRange(offset, address, length)) return 0;
    const bool ok=transfer(device, offset, reinterpret_cast<void *>(static_cast<std::uintptr_t>(address)), length, true) && flush(device);
    std::fprintf(stderr,"[save] offset=%u bytes=%u ok=%d\n",offset,length,int(ok));
    return ok;
}
