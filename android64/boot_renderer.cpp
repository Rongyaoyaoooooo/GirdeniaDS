#include "boot_renderer.h"

#include <algorithm>
#include <cmath>
#include "ntr/fs.h"
#include "ntr/gx.h"
#include "ntr/mmio.h"

// The resource preview has no active Actor. The upstream smoother tags geometry
// with the active Actor pointer when a scene supplies one.
extern "C" {
void *data_020a4b68 = nullptr;
}

namespace sm64ds::android {

bool BootRenderer::load(const char *rom_path) {
    if (!ntr::fs_mount_rom(rom_path)) {
        error_ = "无法读取神游 ROM 的资源目录";
        return false;
    }
    if (!ntr::io_init()) {
        error_ = "无法初始化原生图形内存\n";
        error_ += ntr::io_reserve_detail();
        return false;
    }
    if (!ntr::bmd_load_path("data/DSMT/face_demo_mario.bmd", model_)
            || !ntr::bca_load_path("data/DSMT/face_demo_wait_mario.bca", animation_)) {
        error_ = "无法读取启动模型和动画";
        return false;
    }
    // This orthographic resource preview allows inspection from either side.
    // The game scene's camera and its material culling remain a later integration.
    for (auto &material : model_.materials) material.polygon_attr |= 0xC0u;
    ntr::configure_aspect(0);
    ntr::gx_configure_texture_filter(0);
    submit(0, 0, false);
    std::size_t count = 0;
    const auto *triangles = ntr::gx_polygons(count);
    if (count == 0) {
        error_ = "启动模型未输出三角形";
        return false;
    }
    float minimum_x = 1e30f;
    float maximum_x = -1e30f;
    float minimum_y = 1e30f;
    float maximum_y = -1e30f;
    for (std::size_t index = 0; index < count; ++index) {
        for (const auto &vertex : triangles[index].v) {
            minimum_x = std::min(minimum_x, vertex.x);
            maximum_x = std::max(maximum_x, vertex.x);
            minimum_y = std::min(minimum_y, vertex.y);
            maximum_y = std::max(maximum_y, vertex.y);
        }
    }
    const float width = std::max(maximum_x - minimum_x, 1e-6f);
    const float height = std::max(maximum_y - minimum_y, 1e-6f);
    scale_ = std::min(ntr::SCREEN_W * 0.72f / width, ntr::SCREEN_H * 0.72f / height);
    offset_x_ = -(minimum_x + maximum_x - ntr::SCREEN_W) * scale_ / ntr::SCREEN_W;
    offset_y_ = (minimum_y + maximum_y - ntr::SCREEN_H) * scale_ / ntr::SCREEN_H;
    return true;
}

void BootRenderer::submit(float yaw, float pitch, bool fitted) {
    ntr::gx_reset();
    ntr::gx_write_port(0x04000440, 0);
    ntr::gx_write_port(0x04000454, 0);
    if (fitted) {
        const float cx = std::cos(yaw);
        const float sx = std::sin(yaw);
        const float cy = std::cos(pitch);
        const float sy = std::sin(pitch);
        const float transform[16] = {
            scale_ * cx, scale_ * sx * sy, -sx * cy, 0,
            0, scale_ * cy, sy, 0,
            scale_ * sx, -scale_ * cx * sy, cx * cy, 0,
            offset_x_, offset_y_, 0, 1,
        };
        for (float value : transform) {
            ntr::gx_write_port(0x04000458, static_cast<std::uint32_t>(static_cast<int>(value * 4096)));
        }
    }
    ntr::gx_write_port(0x04000440, 1);
    ntr::gx_write_port(0x04000454, 0);
    ntr::gx_write_port(0x04000580, (255u << 16) | (191u << 24));
    ntr::gx_write_port(0x040004A4, (31u << 16) | 0xC0u);
    ntr::gx_write_port(0x04000480, 0x7FFF);
    ntr::gx_set_light(0, -0.3f, -0.5f, -0.8f, 0x7FFF);
    ntr::gx_enable_lights(1);
    ntr::bmd_set_animation(&animation_);
    ntr::bmd_submit(model_);
    ntr::bmd_set_animation(nullptr);
}

void BootRenderer::render(float yaw, float pitch) {
    for (auto &row : framebuffer_.px) {
        std::fill(std::begin(row), std::end(row), 0xFF101820);
    }
    submit(yaw, pitch, true);
    ntr::gx_polygons(triangles_);
    ntr::gx_render(framebuffer_);
}

bool BootRenderer::write_bitmap(const char *path) const {
    return ntr::ppu_write_bmp(path, framebuffer_);
}

}  // namespace sm64ds::android
