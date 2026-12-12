#include <cstddef>
#include <cstdint>
#include <cstdio>

#include "Timer.h"
#include "dFader_c.h"

int main() {
    std::printf("{\"pointer_bytes\":%zu,\"timer_bytes\":%zu,"
                "\"timer_running_offset\":%zu,\"fader_bytes\":%zu,"
                "\"fader_interp_offset\":%zu,\"fader_speed_offset\":%zu}\n",
                sizeof(void *), sizeof(Timer), offsetof(Timer, mIsRunning),
                sizeof(dFader_c), offsetof(dFader_c, currInterp), offsetof(dFader_c, speed));
}
