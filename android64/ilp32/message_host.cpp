#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <initializer_list>
#include <sys/mman.h>
#include "../build/ilp32/message-fixtures.h"
extern "C" void sm64ds_enter_low_stack(void (*)(void *), void *, void *);
extern "C" void sm64ds_message_probe(void *);
bool sm64ds_native_filesystem_open(const char *);
extern "C" [[noreturn]] void sm64ds_platform_panic(std::uint32_t code) {
    std::fprintf(stderr, "Native Message failed: %u\n", code); std::abort();
}
extern "C" [[noreturn]] void OS_Terminate() { sm64ds_platform_panic(761); }
extern "C" int Mg_GetWorkBuffer() { sm64ds_platform_panic(762); }
static std::uint32_t result[11];
int main(int argc, char **argv) {
    if (argc != 2 || !sm64ds_native_filesystem_open(argv[1])) return 3;
    for (auto address : {0x20000000u, 0x30000000u}) {
        const unsigned size = address == 0x20000000u ? 0x400000 : 0x1000000;
        if (mmap(reinterpret_cast<void *>(static_cast<std::uintptr_t>(address)), size, PROT_READ | PROT_WRITE,
                 MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0) == MAP_FAILED) return 2;
    }
    sm64ds_enter_low_stack(sm64ds_message_probe, result, reinterpret_cast<void *>(0x20400000));
    const bool passed = result[0] == 1 && result[1] == chineseBankCrc && result[2] == 1 && result[3] == 711
        && result[4] == 45152 && result[5] == glyphGoldenCrc && result[6] == 41953
        && result[7] == 40 && result[8] == 160 && result[9] == lineGoldenCrc && result[10] == 1;
    const char *keys[] = {"loaded", "bank_crc32", "original_section_pointers", "messages", "glyph_cases",
        "glyph_crc32", "half_width_checks", "measure_checks", "original_layout_checks", "layout_crc32", "heap_restored"};
    std::printf("{\"arm64_native\":true,\"chinese_double_byte\":true");
    for (unsigned i = 0; i < 11; ++i) std::printf(",\"%s\":%u", keys[i], result[i]);
    std::printf(",\"passed\":%s}\n", passed ? "true" : "false");
    return passed ? 0 : 1;
}
