// The original fatal loop calls this DS debug-screen/input routine forever.
// Native execution reports the fatal condition and terminates instead of
// waiting on DS scanline hardware or invoking a cartridge reboot. The actual
// watchdog/exception decision and func_02013f28's IRQ-disable remain original.
#include "types.h"
extern "C" [[noreturn]] void sm64ds_platform_panic(u32);

[[noreturn]] void func_02013f4c() {
    sm64ds_platform_panic(805); // Original game fatal-error path was entered.
}
