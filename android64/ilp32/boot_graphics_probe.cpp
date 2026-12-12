// Component test of the original BOOT graphics initialization. This deliberately
// stops at the first audio request; it does not report a completed scene or job.
#include "dScBoot_c.h"
#include "Sound.h"
#include "AsyncJob.h"

extern "C" {
extern int GXi_DmaId;
extern u8 gMainScreenLayers, gSubScreenLayers;
extern int data_0208ee44;
extern u16 data_0209d3ac[];
[[noreturn]] void sm64ds_boot_graphics_boundary(u32, u32, u32, u32, u32);
[[noreturn]] void sm64ds_platform_panic(u32);
void GX_InitGXState();
}
alignas(16) static u8 sceneStorage[sizeof(dScBoot_c)];
static dScBoot_c *scene;

namespace Sound {
u32 Play2D(u32 group, u32 id) {
    sm64ds_boot_graphics_boundary(group, id, scene->mFadeTimer,
                                 gMainScreenLayers, gSubScreenLayers);
}
}
// A guard for the next, deliberately excluded subsystem. This symbol is never
// a provider in the engine build, and reaching it makes this component fail.
extern "C" int func_0201a244(AsyncJobCallback, int, int, void *, int) {
    sm64ds_platform_panic(602);
}
extern "C" void func_0201a2f8(int) { sm64ds_platform_panic(607); }
extern "C" void sm64ds_boot_graphics_probe(void *) {
    GXi_DmaId = -1;
    GX_InitGXState();
    // InitResources accesses only its own fields and platform globals up to
    // the audio boundary. It is called directly; no object/vtable is faked.
    scene = reinterpret_cast<dScBoot_c *>(sceneStorage);
    scene->dScBoot_c::InitResources();
    sm64ds_platform_panic(603);
}
