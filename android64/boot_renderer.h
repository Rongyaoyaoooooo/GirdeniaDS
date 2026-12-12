#pragma once

#include <cstddef>
#include <string>
#include <vector>
#include "ntr/bmd.h"
#include "ntr/ppu.h"

namespace sm64ds::android {

class BootRenderer {
public:
    bool load(const char *rom_path);
    void render(float yaw, float pitch);
    const ntr::Framebuffer &frame() const { return framebuffer_; }
    const std::string &error() const { return error_; }
    std::size_t triangle_count() const { return triangles_; }
    bool write_bitmap(const char *path) const;

private:
    ntr::BmdModel model_;
    std::vector<unsigned char> animation_;
    ntr::Framebuffer framebuffer_{};
    std::string error_;
    std::size_t triangles_ = 0;
    float scale_ = 1;
    float offset_x_ = 0;
    float offset_y_ = 0;
    void submit(float yaw, float pitch, bool fitted);
};

}  // namespace sm64ds::android
