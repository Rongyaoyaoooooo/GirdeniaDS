#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

#include "platform.h"
#include "ique_files.h"
#include "Timer.h"
#include "LevelRng.h"
#include "nitro/fx/fx_vec.h"
#include "math/Matrix.h"
#include "math/Quaternion.h"
#include "ntr/fs.h"
#include "ntr/lz77.h"

extern "C" void sm64ds_hal_advance_ticks(s64 amount);
extern "C" void Matrix3x3_FromQuaternion(const Quaternion *, Matrix3x3 *);
extern "C" int ApproachAngle(short *, short, int, int, int);
int ApproachLinear(int &, int, int);

// Timer.cpp's static seed initialization calls the matched scalar store.
// Its RNG destructor has an empty body in the recovered implementation.
extern "C" void func_0203b9b4(int *destination, int value) {
    *destination = value;
}
LevelRng::~LevelRng() {}

namespace {

int failures;
int checks;

void check(bool condition, const char *description) {
    ++checks;
    if (!condition) {
        ++failures;
        std::fprintf(stderr, "FAIL %s\n", description);
    }
}

void check_math() {
    constexpr int one = 4096;
    VecFx32 x{one, 0, 0};
    VecFx32 y{0, one, 0};
    VecFx32 result{};
    check(VEC_DotProduct(&x, &x) == one, "fixed-point unit dot");
    check(VEC_DotProduct(&x, &y) == 0, "orthogonal dot");
    VEC_CrossProduct(&x, &y, &result);
    check(result.x == 0 && result.y == 0 && result.z == one, "cross-product orientation");
    VEC_CrossProduct(&x, &y, &x);
    check(x.x == 0 && x.y == 0 && x.z == one, "cross-product output alias");
    VecFx32 a{-one, one / 2, one * 2};
    VecFx32 b{one / 2, one, -one};
    check(VEC_DotProduct(&a, &b) == -2 * one, "signed fixed-point dot");

    Quaternion identity{0, 0, 0, one};
    Matrix3x3 matrix{};
    Matrix3x3_FromQuaternion(&identity, &matrix);
    for (int i = 0; i < 9; ++i) {
        check(matrix.m[i] == (i % 4 == 0 ? one : 0), "identity quaternion matrix");
    }

    int value = 0;
    check(ApproachLinear(value, one, 1024) == 0 && value == 1024, "linear approach step");
    value = one - 1;
    check(ApproachLinear(value, one, 1024) == 1 && value == one, "linear approach clamp");
    short angle = 0;
    ApproachAngle(&angle, 1024, 4, 256, 16);
    check(angle == 256, "angle approach native EABI bridge");
}

void check_timer() {
    Timer timer{};
    timer.ResetTimer();
    check(timer.GetTime() == 0 && !timer.mIsRunning, "timer reset");
    timer.StartTimer();
    sm64ds_hal_advance_ticks(1000);
    check(timer.GetTime() == 1000, "timer running");
    timer.StopTimer();
    sm64ds_hal_advance_ticks(1000);
    check(timer.GetTime() == 1000, "timer stopped");
    timer.StartTimer();
    sm64ds_hal_advance_ticks(1000);
    check(timer.GetTime() == 2000, "timer resume");
}

void check_touch() {
    using sm64ds::android::map_touch;
    auto center = map_touch(480, 360, 960, 720, true);
    check(center.pressed && center.x == 128 && center.y == 96, "RG DDS lower screen center");
    auto edge = map_touch(959, 719, 960, 720, true);
    check(edge.pressed && edge.x == 255 && edge.y == 191, "RG DDS lower screen edge");
    auto letterbox = map_touch(0, 360, 1200, 720, true);
    check(!letterbox.pressed, "letterbox touch exclusion");
    check(!map_touch(480, 360, 960, 720, false).pressed, "touch release");
    check(!map_touch(0, 0, 0, 0, true).pressed, "detached surface");
}

bool inspect_rom(const char *path, const char *catalog_path) {
    std::FILE *file = std::fopen(path, "rb");
    if (!file) {
        std::fprintf(stderr, "Cannot open ROM\n");
        return false;
    }
    unsigned char header[32]{};
    const auto read = std::fread(header, 1, sizeof header, file);
    std::fclose(file);
    if (read != sizeof header || std::memcmp(header + 12, "ASMC", 4) != 0) {
        std::fprintf(stderr, "Expected iQue ASMC ROM\n");
        return false;
    }
    if (!ntr::fs_mount_rom(path)) {
        std::fprintf(stderr, "Cannot mount NitroFS\n");
        return false;
    }
    if (!sm64ds::android::load_handle_catalog(catalog_path)) {
        std::fprintf(stderr, "Cannot validate iQue resource handle catalog\n");
        ntr::fs_unmount();
        return false;
    }

    int named = 0;
    int compressed = 0;
    int models = 0;
    int messages = 0;
    std::uint64_t unpacked_bytes = 0;
    for (int id = 0; id < ntr::fs_file_count(); ++id) {
        std::string name = ntr::fs_path(id);
        if (name.empty()) {
            continue;
        }
        ++named;
        models += name.size() >= 4 && name.compare(name.size() - 4, 4, ".bmd") == 0;
        if (name.find("message/") != std::string::npos) {
            ++messages;
            std::fprintf(stderr, "message resource %d %s\n", id, name.c_str());
        }
        const int size = ntr::fs_size(id);
        if (size < 0 || size > 64 * 1024 * 1024) {
            check(false, "NitroFS file size");
            continue;
        }
        if (size == 0) {
            continue;
        }
        std::vector<unsigned char> bytes(size);
        check(ntr::fs_read(id, bytes.data(), size) == size, "NitroFS complete read");
        if (size < 4 || std::memcmp(bytes.data(), "LZ77", 4) != 0) {
            continue;
        }
        ++compressed;
        const int unpacked_size = ntr::lz77_size(bytes.data(), size);
        if (unpacked_size <= 0 || unpacked_size > 64 * 1024 * 1024) {
            check(false, "compressed resource size");
            continue;
        }
        std::vector<unsigned char> unpacked(unpacked_size);
        check(ntr::lz77_unpack(bytes.data(), size, unpacked.data(), unpacked_size) == unpacked_size,
              "compressed resource full decode");
        unpacked_bytes += unpacked_size;
    }
    std::printf("{\"rom_code\":\"ASMC\",\"fat_files\":%d,\"overlays\":%d,"
                "\"named_files\":%d,\"compressed_files\":%d,\"models\":%d,"
                "\"message_files\":%d,\"unpacked_bytes\":%llu}\n",
                ntr::fs_file_count(), ntr::fs_overlay_count(), named, compressed, models,
                messages, static_cast<unsigned long long>(unpacked_bytes));
    check(named > 0 && models > 0 && messages > 0, "iQue resource classes found");
    for (std::uint32_t handle = 0; handle < sm64ds::android::handle_count(); ++handle) {
        const int id = ntr::fs_id_by_asset(handle);
        check(id >= 0 && ntr::fs_size(id) >= 0 && *ntr::fs_path(id), "native asset handle lookup");
    }
    check(ntr::fs_id_by_asset(0xffffffffu) == -1, "invalid asset handle");
    std::printf("{\"validated_native_handles\":%zu}\n", sm64ds::android::handle_count());
    ntr::fs_unmount();
    return true;
}

}  // namespace

int main(int argc, char **argv) {
    if (argc != 3) {
        std::fprintf(stderr, "Usage: sm64ds-native-probe <local-ASMC.nds> <handles.tsv>\n");
        return 2;
    }
    check_math();
    check_timer();
    check_touch();
    const bool mounted = inspect_rom(argv[1], argv[2]);
    std::printf("{\"architecture\":\"aarch64\",\"pointer_bytes\":%zu,"
                "\"checks\":%d,\"failures\":%d,\"rom_mounted\":%s}\n",
                sizeof(void *), checks, failures, mounted ? "true" : "false");
    return mounted && failures == 0 ? 0 : 1;
}
