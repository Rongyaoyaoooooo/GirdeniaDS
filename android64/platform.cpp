#include "platform.h"

#include <algorithm>
#include <cmath>

namespace sm64ds::android {

TouchState map_touch(float x, float y, int width, int height, bool pressed) {
    if (!pressed || width <= 0 || height <= 0 || !std::isfinite(x) || !std::isfinite(y)) {
        return {};
    }

    const float scale = std::min(width / 256.0f, height / 192.0f);
    const float left = (width - 256 * scale) / 2;
    const float top = (height - 192 * scale) / 2;
    const float ds_x = (x - left) / scale;
    const float ds_y = (y - top) / scale;
    if (ds_x < 0 || ds_x >= 256 || ds_y < 0 || ds_y >= 192) {
        return {};
    }
    return {static_cast<int>(ds_x), static_cast<int>(ds_y), true};
}

}  // namespace sm64ds::android
