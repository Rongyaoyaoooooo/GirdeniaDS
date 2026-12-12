#ifndef SM64DS_ANDROID64_PLATFORM_H
#define SM64DS_ANDROID64_PLATFORM_H

#include <cstdint>

namespace sm64ds::android {

// This input backend targets Android's 64-bit process ABI.
static_assert(sizeof(void *) == 8);

struct TouchState {
    int x = 0;
    int y = 0;
    bool pressed = false;
};

// Input coordinates are relative to the lower screen's content view.
TouchState map_touch(float x, float y, int width, int height, bool pressed);

}  // namespace sm64ds::android

#endif
