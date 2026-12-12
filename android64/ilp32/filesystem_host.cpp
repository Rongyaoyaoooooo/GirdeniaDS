#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <initializer_list>
#include <sys/mman.h>
extern "C" void sm64ds_enter_low_stack(void (*)(void *), void *, void *);
extern "C" void sm64ds_filesystem_probe(void *);
bool sm64ds_native_filesystem_open(const char *);
extern "C" [[noreturn]] void sm64ds_platform_panic(std::uint32_t code) {
    std::fprintf(stderr, "Native filesystem failed: %u\n", code); std::abort();
}
extern "C" [[noreturn]] void OS_Terminate() { sm64ds_platform_panic(703); }
extern "C" int Mg_GetWorkBuffer() { sm64ds_platform_panic(704); }
static std::uint32_t result[29];
int main(int argc, char **argv) {
    if (argc != 2 || !sm64ds_native_filesystem_open(argv[1])) return 3;
    for (auto address : {0x20000000u, 0x30000000u}) {
        const unsigned size = address == 0x20000000u ? 0x400000 : 0x1000000;
        if (mmap(reinterpret_cast<void *>(static_cast<std::uintptr_t>(address)), size, PROT_READ | PROT_WRITE,
                 MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0) == MAP_FAILED) return 2;
    }
    for (auto address : {0x04000000u, 0x05000000u, 0x06000000u}) {
        const unsigned size = address == 0x06000000u ? 0x900000 : 0x4000;
        if (mmap(reinterpret_cast<void *>(static_cast<std::uintptr_t>(address)), size, PROT_READ | PROT_WRITE,
                 MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0) == MAP_FAILED) return 2;
    }
    sm64ds_enter_low_stack(sm64ds_filesystem_probe, result, reinterpret_cast<void *>(0x20400000));
    const bool passed = result[0] == 1 && result[1] == 1 && result[2] == 2058 && result[3] == 2058
        && result[4] == 2058 && result[6] == 3 && result[7] == 2058 && result[8] == 2058
        && result[9] == 1 && result[10] == 3 && result[11] == 13 && result[12] == 370
        && result[13] == 370 && result[15] == 13 && result[16] == 1 && result[17] == 1
        && result[18] == 2428 && result[19] == 2428 && result[20] == 2428 && result[21] == 2428 && result[22] == 2428
        && result[23] == 2 && result[24] == 2 && result[25] == 2 && result[26] == 1 && result[27] == 1 && result[28] == 1;
    const char *keys[] = {"initialized", "rom_tables_cached", "asset_count", "native_handle_checks",
        "rom_crc_checks", "rom_bytes", "path_roundtrips", "eof_checks", "async_completion_checks",
        "priority_restored", "watchdog_test_interactions", "archives_mounted", "archive_members",
        "archive_crc_checks", "archive_bytes", "archive_tables_cached", "rom_tables_released", "heap_restored",
        "original_loadfile_crc_checks", "shared_file_id_checks", "shared_file_crc_checks", "shared_reference_checks", "shared_release_checks",
        "original_raw_loader_checks", "original_prefix_loader_checks", "unflushed_loader_checks", "primary_font_checked", "secondary_font_checked", "font_state_reset"};
    std::printf("{\"arm64_native\":true,\"original_sdk_filesystem\":true,\"original_asset_table_initializer\":true");
    for (unsigned i = 0; i < 29; ++i) std::printf(",\"%s\":%u", keys[i], result[i]);
    std::printf(",\"passed\":%s}\n", passed ? "true" : "false");
    return passed ? 0 : 1;
}
