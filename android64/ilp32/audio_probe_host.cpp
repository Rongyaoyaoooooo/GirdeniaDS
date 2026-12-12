#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <sys/mman.h>
bool sm64ds_native_audio_open(const char *);
extern "C" void sm64ds_enter_low_stack(void (*)(void *), void *, void *);
extern "C" void sm64ds_audio_probe(void *);
extern "C" [[noreturn]] void sm64ds_platform_panic(std::uint32_t code) {
    std::fprintf(stderr, "Silent device contract failed: %u\n", code); std::abort();
}
static std::uint32_t result[16];
int main(int argc, char **argv) {
    if (argc != 2 || sm64ds_native_audio_open("/dev/null") || !sm64ds_native_audio_open(argv[1])) return 2;
    if (mmap(reinterpret_cast<void *>(0x20000000), 0x400000, PROT_READ | PROT_WRITE,
             MAP_PRIVATE | MAP_ANONYMOUS | MAP_FIXED_NOREPLACE, -1, 0) == MAP_FAILED) return 3;
    sm64ds_enter_low_stack(sm64ds_audio_probe, result, reinterpret_cast<void *>(0x20400000));
    bool passed = result[0] == 1 && result[1] == 0 && result[2] == 2 && result[3] == 0x20
        && result[4] == 59 && result[5] > 500 && result[6] == 4 && result[7] == 1
        && result[8] == 282 && result[9] == 4456832 && result[10] == 1 && result[11] == 56
        && result[12] == 1 && result[13] == 4 && result[14] == 1 && result[15] == 4;
    std::printf("{\"metadata_ready\":%u,\"audio_output_enabled\":%u,\"selected_group\":%u,"
                "\"selected_bank\":%u,\"group_activations\":%u,\"group_entries\":%u,"
                "\"playback_rejections\":%u,\"frames\":%u,\"archive_files\":%u,\"archive_bytes\":%u,"
                "\"silent_state_checked\":%u,\"all_groups_checked\":%u,\"bad_refs_rejected\":%u,"
                "\"failure_returns_checked\":%u,\"empty_handle_checked\":%u,\"game_pointer_bytes\":%u,\"passed\":%s}\n",
                result[0], result[1], result[2], result[3], result[4], result[5], result[6], result[7],
                result[8], result[9], result[10], result[11], result[12], result[13], result[14], result[15],
                passed ? "true" : "false");
    return passed ? 0 : 1;
}
