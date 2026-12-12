#include "types.h"
#include "Timer.h"
#include "dFader_c.h"

static_assert(sizeof(void *) == 4, "Game pointers retain the cartridge width");
static_assert(sizeof(Timer) == 12, "Timer cartridge layout");
static_assert(sizeof(dFader_c) == 12, "Fader cartridge layout");
static_assert(__builtin_offsetof(dFader_c, currInterp) == 4, "Fader interpolation offset");

extern "C" int sm64ds_ilp32_layout() {
    return sizeof(void *) | (sizeof(Timer) << 8) | (sizeof(dFader_c) << 16);
}

extern "C" void sm64ds_ilp32_store(int *value, int next) {
    *value = next;
}

extern "C" int sm64ds_ilp32_callback(int (*callback)(int), int value) {
    return callback(value);
}

extern "C" void sm64ds_ilp32_set_fader(dFader_c *fader, int value) {
    fader->currInterp = value;
}

extern "C" {
void (*sm64ds_ilp32_function_table[])(int *, int) = {sm64ds_ilp32_store};
}
