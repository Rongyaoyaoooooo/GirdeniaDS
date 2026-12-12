#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <unistd.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include "backup_probe_result.h"
bool sm64ds_native_backup_open(const char *);
void sm64ds_native_backup_close();
extern "C" void sm64ds_enter_low_stack(void (*)(void *), void *, void *);
extern "C" void sm64ds_backup_probe(void *);
extern "C" [[noreturn]] void sm64ds_platform_panic(std::uint32_t code) {
    std::fprintf(stderr, "Backup probe failed: %u\n", code); std::abort();
}
extern "C" [[noreturn]] void OS_Terminate() { sm64ds_platform_panic(300); }
static BackupProbeResult result;
int main() {
    char directory[] = "/data/local/tmp/sm64ds-backup-test-XXXXXX";
    if (!mkdtemp(directory)) return 2;
    char path[160], invalid[160];
    std::snprintf(path, sizeof path, "%s/eeprom.sav", directory);
    std::snprintf(invalid, sizeof invalid, "%s/wrong-size.sav", directory);
    const char sentinel[] = "existing wrong-size save must survive";
    int fd = open(invalid, O_CREAT | O_EXCL | O_RDWR | O_CLOEXEC, 0600);
    if (fd < 0 || write(fd, sentinel, sizeof sentinel) != sizeof sentinel) return 2;
    close(fd);
    const bool refused = !sm64ds_native_backup_open(invalid);
    char check[sizeof sentinel];
    struct stat stat;
    fd = open(invalid, O_RDONLY | O_CLOEXEC);
    const bool protectedExisting = refused && fd >= 0 && fstat(fd, &stat) == 0 && stat.st_size == sizeof sentinel
        && read(fd, check, sizeof check) == sizeof check && !std::memcmp(check, sentinel, sizeof check);
    if (fd >= 0) close(fd);
    if (!sm64ds_native_backup_open(path)) return 2;
    fd = open(path, O_RDONLY | O_CLOEXEC);
    unsigned char raw[8192];
    bool erased = fd >= 0 && read(fd, raw, sizeof raw) == sizeof raw;
    if (fd >= 0) close(fd);
    for (auto byte : raw) erased &= byte == 0xff;
    if (mmap(reinterpret_cast<void *>(0x20000000), 0x400000, PROT_READ | PROT_WRITE,
             MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0) == MAP_FAILED) return 2;
    sm64ds_enter_low_stack(sm64ds_backup_probe, &result, reinterpret_cast<void *>(0x20400000));
    fd = open(path, O_RDONLY | O_CLOEXEC);
    bool exactEncoding = fd >= 0 && read(fd, raw, sizeof raw) == sizeof raw;
    if (fd >= 0) close(fd);
    unsigned char expected[78]; unsigned checksum = 0;
    std::memcpy(expected + 2, "ds mario", 8);
    for (unsigned i = 2; i < 10; ++i) checksum += expected[i];
    for (unsigned i = 0; i < 68; ++i) {
        expected[10 + i] = i * 73 + 19;
        checksum = (((checksum << 1) | (checksum >> 15)) & 65535) ^ expected[10 + i];
    }
    expected[0] = checksum & 255; expected[1] = checksum >> 8;
    exactEncoding &= !std::memcmp(raw + 128, expected, sizeof expected)
        && !std::memcmp(raw + 4096 + 128, expected, sizeof expected);
    for (unsigned i = 0; i < sizeof raw; ++i)
        if (!(i >= 128 && i < 128 + sizeof expected) && !(i >= 4224 && i < 4224 + sizeof expected))
            exactEncoding &= raw[i] == 255;
    result.phase = 1;
    sm64ds_enter_low_stack(sm64ds_backup_probe, &result, reinterpret_cast<void *>(0x20400000));
    sm64ds_native_backup_close();
    if (!sm64ds_native_backup_open(path)) return 2;
    result.phase = 2;
    sm64ds_enter_low_stack(sm64ds_backup_probe, &result, reinterpret_cast<void *>(0x20400000));
    sm64ds_native_backup_close();
    const bool passed = protectedExisting && erased && exactEncoding && result.blank
        && result.capacity == 8192 && result.type == 0xd01 && result.lockCount == 48 && result.lockExhausted
        && result.lockReused && result.bounds && result.async && result.write && result.read && result.mirror
        && result.corrupt && result.persisted && result.lockWaited && result.lockNested && result.lockWoke
        && result.pointerBytes == 4;
    std::printf("{\"passed\":%s,\"original_savedata2\":true,\"title_entered\":false,\"protected_existing\":%u,"
        "\"erased_ff\":%u,\"exact_primary_mirror_encoding\":%u,\"blank_returns_2\":%u,\"capacity\":%u,\"type\":%u,"
        "\"lock_ids\":%u,\"exhausted_minus3\":%u,\"lock_reused\":%u,\"bounds_rejected\":%u,\"async_result\":%u,"
        "\"write\":%u,\"read\":%u,\"mirror_fallback\":%u,\"both_corrupt_returns_1\":%u,\"persisted_reopen\":%u,"
        "\"lock_waited\":%u,\"nested_lock_held\":%u,\"lock_woke\":%u,\"game_pointer_bytes\":%u}\n",
        passed ? "true" : "false", protectedExisting, erased, exactEncoding, result.blank, result.capacity,
        result.type, result.lockCount, result.lockExhausted, result.lockReused, result.bounds, result.async,
        result.write, result.read, result.mirror, result.corrupt, result.persisted,
        result.lockWaited, result.lockNested, result.lockWoke, result.pointerBytes);
    // Only files created in this invocation's exclusive temporary directory.
    unlink(path); unlink(invalid); rmdir(directory);
    return passed ? 0 : 1;
}
