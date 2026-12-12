#include "dScBoot_c.h"
#include "SpawnInfo.h"
#include "nitro/os/thread.h"
#include "engine_result.h"

extern dScBoot_c *dScBoot_c_classInit();
static_assert(sizeof(void *) == 4 && sizeof(fBase_c::ProcessFunction) == 8,
              "Native startup requires the verified cartridge layouts");

extern "C" {
extern BaseSpawnInfo<fBase_c> g_profile_BOOT;
extern BaseSpawnInfo<fBase_c> g_profile_DSMT;
extern BaseSpawnInfo<fBase_c> **data_020a4bb8;
extern OSThread data_0209d5b8;
int func_0201a1bc();
void sm64ds_native_scene_setup();
void sm64ds_native_frame(u32);
void sm64ds_native_set_input(u32, u32, u32, u32);
u32 sm64ds_native_title_ready();
u32 sm64ds_native_read_input(u32);
extern fBase_c *gCurrentScene;
}
void ClearSaveBlock();
void func_02019440();
void func_02042f68(int, unsigned char *);
static BaseSpawnInfo<fBase_c> *nativeProfiles[0x187];

// The real factory constructs the original fBase/dBase/dScene chain. No scene
// result is fabricated here; InitResources dispatches through the native vtable.
extern "C" void sm64ds_native_boot_entry(void *context) {
    BootEntryResult &result = *static_cast<BootEntryResult *>(context);
    result.pointerBytes = sizeof(void *);
    result.objectBytes = sizeof(dScBoot_c);
    // Use the verified ROM BOOT profile and original constructor/lifecycle
    // chain. The registry is limited to modules integrated in this executable.
    nativeProfiles[0] = &g_profile_BOOT;
    nativeProfiles[1] = &g_profile_DSMT;
    data_020a4bb8 = nativeProfiles;
    ClearSaveBlock();
    unsigned char saveMagic[] = "ds mario";
    func_02042f68(0xd01, saveMagic);
    func_02019440();
    sm64ds_native_scene_setup();
    dScene_c::PrepareToSpawnBoot();
    dScBoot_c *boot = (dScBoot_c *)dScene_c::SpawnIfNecessary();
    result.object = (u32)boot;
    result.initialized = boot && boot->aliveState == 1;
    result.alive = boot ? boot->aliveState : 0;
    result.activeScene = boot ? boot->actorID : 0xffffffffu;
    if (!func_0201a1bc()) OS_JoinThread(&data_0209d5b8);
    result.jobComplete = func_0201a1bc();
    for (u32 frame = 0; frame < result.requestedFrames; ++frame) {
        if (result.requestedFrames == ~0u || result.tapFrame == ~1u) {
            u32 input[4];
            if (!sm64ds_native_read_input((u32)input)) break;
            sm64ds_native_set_input(input[0], input[1], input[2], input[3]);
        }
        if (frame == result.tapFrame) sm64ds_native_set_input(0, 1, 128, 96);
        if (result.tapFrame != ~0u && frame == result.tapFrame + 1) sm64ds_native_set_input(0, 0, 255, 255);
        sm64ds_native_frame(frame);
        ++result.frames;
        result.activeScene = gCurrentScene ? gCurrentScene->actorID : 0xffffffffu;
        result.alive = gCurrentScene ? gCurrentScene->aliveState : 0;
        if (result.activeScene == 1 && result.alive == 1) ++result.titleSceneFrames;
        if (sm64ds_native_title_ready()) result.titleEntered = 1;
    }
}
