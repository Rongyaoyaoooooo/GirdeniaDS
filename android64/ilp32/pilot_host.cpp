#include <cstdint>
#include <cstdio>

extern "C" int sm64ds_ilp32_layout();
extern "C" void sm64ds_ilp32_store(int *, int);
extern "C" int sm64ds_ilp32_callback(int (*)(int), int);
extern "C" void sm64ds_ilp32_set_fader(void *, int);
extern "C" std::uint32_t sm64ds_ilp32_function_table[];

static int value;
static std::uint32_t fader[3];

static int plus_seven(int input) {
    return input + 7;
}

int main() {
    sm64ds_ilp32_store(&value, 1234);
    sm64ds_ilp32_set_fader(fader, 4096);
    const int callback = sm64ds_ilp32_callback(plus_seven, 5);
    const auto function_address = reinterpret_cast<std::uintptr_t>(sm64ds_ilp32_store);
    const bool passed = value == 1234 && fader[1] == 4096 && callback == 12
        && sm64ds_ilp32_layout() == 0x0c0c04 && function_address < 0x100000000ULL
        && sm64ds_ilp32_function_table[0] == function_address;
    std::printf("{\"arm64_native\":true,\"game_pointer_bytes\":4,\"fader_bytes\":12,"
                "\"interp_offset\":4,\"low_code_address\":%llu,\"passed\":%s}\n",
                static_cast<unsigned long long>(function_address), passed ? "true" : "false");
    return passed ? 0 : 1;
}
