// Finite native driver of the original frame/lifecycle functions. Android
// supplies sampled input and VBlank timing, on the live cooperative SDK thread.
#include "dScene_c.h"
#include "PlayerInput.h"
#include "private/controller_input.h"
#include "private/player_input_record.h"
#include "nitro/gx/g2.h"
#include "nitro/gx/gx.h"
#include "nitro/gx/g3imm_light.h"
#include "nitro/os/thread.h"
#include "nitro/os/interrupt.h"
#include "nitro/os/system.h"
#include "Ov007Work.h"
#include "Ov007MenuState.h"
#include "Ov007Model.h"
#include "Ov007Figure.h"
extern "C" {
void sm64ds_native_frame_begin(u32);
void sm64ds_native_frame_present(u32);
void sm64ds_silent_mix_tick();
u32 sm64ds_pump_alarms();
u32 sm64ds_interrupt_state();
void func_0203e0ac();
void func_0203bb60();
void func_0203bc7c();
void func_0203b684();
void func_0201a5cc();
void func_020190b8();
extern PadData data_020a0e58[4];
extern u8 data_0209d4e8, data_0209d4f0, data_0209ee90[];
extern u16 data_0209d534[];
extern int data_0209d50c, data_0209d51c, data_020a0db0;
extern fBase_c *gCurrentScene;
extern u8 data_02092660;
extern u16 gNextSceneId;
extern s8 gNextSublevel;
extern int data_020758c8[];
u32 sm64ds_overlay_supported(u32);
u32 sm64ds_stage_preview(u32, u32, u32);
}
void LoadOrUnloadObjectOverlays(void (*)(int), int);
static u32 stageModules[12], moduleCount;
static void recordStageModule(int id) {
    if (moduleCount < 12) stageModules[moduleCount] = id;
    ++moduleCount;
}
static void previewStageTransition() {
    if (data_02092660 || gNextSceneId != 3 ||
        (gNextSublevel == 1 && sm64ds_overlay_supported(2)) ||
        (gNextSublevel == 2 && sm64ds_overlay_supported(10)) ||
        (gNextSublevel == 6 && sm64ds_overlay_supported(14)) ||
        (gNextSublevel == 7 && sm64ds_overlay_supported(15)) ||
        (gNextSublevel == 29 && sm64ds_overlay_supported(37)) ||
        (gNextSublevel == 50 && sm64ds_overlay_supported(58))) return;
    const int level = gNextSublevel;
    if (level < 0 || level >= 52) return;
    moduleCount = 0;
    recordStageModule(2);
    recordStageModule(data_020758c8[level]);
    LoadOrUnloadObjectOverlays(recordStageModule, level);
    // The outgoing scene has completed cleanup. Re-enter the original title
    // through the scene manager only in preview mode. Strict diagnostics
    // continue into the production loader and report the first missing module.
    if (sm64ds_stage_preview(level, (u32)stageModules, moduleCount))
        dScene_c::SetSceneToSpawn(1, 0);
}
void func_0201a4e4();
void func_02019390();
void func_02044120();
void func_02019404();
void func_02023498();
extern "C" u32 sm64ds_active_scene() {
    return gCurrentScene ? gCurrentScene->actorID : 0;
}
extern "C" u32 sm64ds_native_title_ready() {
    // The original title's settled menu, after the touch/opening transition.
    return gCurrentScene && gCurrentScene->actorID == 1 && gCurrentScene->aliveState == 1
        && WORK && WORK->modelReady && WORK->modelGrowth == 0x1000
        && WORK->model && WORK->model->visible && WORK->states[0] && WORK->states[1]
        && WORK->states[2] && WORK->states[0]->currentState == 0
        && WORK->states[1]->currentState == 0 && WORK->states[1]->stateTicks >= 120
        && WORK->states[2]->currentState == 3;
}
extern "C" void sm64ds_title_snapshot(u32 address) {
    u32 *out = (u32 *)address;
    for (u32 i = 0; i < 16; ++i) out[i] = 0;
    if (!gCurrentScene || gCurrentScene->actorID != 1 || !WORK) return;
    out[0] = WORK->frameCount; out[1] = WORK->modelReady; out[2] = WORK->modelGrowth;
    for (u32 i = 0; i < 3; ++i) if (WORK->states[i]) {
        out[3+i*2] = WORK->states[i]->currentState; out[4+i*2] = WORK->states[i]->stateTicks;
    }
    if (WORK->model) { out[9] = WORK->model->visible; out[10] = WORK->model->scale.x; }
    out[11] = WORK->settings ? *((u8 *)WORK->settings + 0x3a) : ~0u;
    if (WORK->figure && WORK->figure->model) {
        out[12] = WORK->figure->model->visible;
        if (WORK->figure->model->boneAnim) {
            out[13] = WORK->figure->model->boneAnim->frame;
            out[14] = WORK->figure->model->boneAnim->frameCount;
            out[15] = WORK->figure->model->boneAnim->speed;
        }
    }
}

extern "C" void sm64ds_native_set_input(u32 keys, u32 down, u32 x, u32 y) {
    data_020a1040.keys = keys & 0x0fff;
    data_020a1040.touch.x = down ? (x > 255 ? 255 : x) : 255;
    data_020a1040.touch.y = down ? (y > 191 ? 191 : y) : 255;
    data_020a1040.touch.touch = down != 0;
    data_020a1040.touch.validity = 0;
    func_0203e0ac();
}
extern "C" void sm64ds_native_scene_setup() {
    func_0201a4e4();
    OS_EnableIrqMask(OS_IE_V_BLANK);
    OS_EnableInterrupts(); REG_IME = 1;
    GX_VBlankIntr(1);
    func_0201a5cc();
    func_0203b684();
    *(s32 *)(data_0209ee90 + 0x44) = 0x100;
    G3_LightVector(GX_LIGHTID_0, 0, -0xb50, -0xb50);
    G3_LightColor(GX_LIGHTID_0, GX_RGB(31, 31, 31));
    REG_DIF_AMB = GX_RGB(31, 31, 31); REG_SPE_EMI = 0;
    G2_SetBlendBrightness(0x3f, 0x1f);
    G2S_SetBlendBrightness(0x3f, 0x1f);
    sm64ds_native_set_input(0, 0, 255, 255);
}
extern "C" void sm64ds_native_frame(u32 frame) {
    sm64ds_native_frame_begin(frame);
    sm64ds_pump_alarms();
    sm64ds_silent_mix_tick();
    data_0209d50c = 2; func_02019390();
    data_0209d50c = 0x16; func_0203bb60();
    data_0209d50c = 0x17; func_0203bc7c();
    const u16 held = data_020a0e58[gActivePlayerSlot].held;
    data_0209d534[data_0209d4e8] = held;
    data_0209d51c = held; data_0209d4e8 = (data_0209d4e8 + 1) & 31;
    func_02023498();
    data_0209d50c = 3;
    previewStageTransition();
    dScene_c::SpawnIfNecessary();
    data_0209d50c = 4; func_02044120();
    data_0209d50c = 5; func_02019404();
    data_0209d50c = 6; ++data_020a0db0;
    OS_DisableIrqMask(OS_IE_V_BLANK);
    func_020190b8(); data_0209d4f0 = 1;
    OS_EnableIrqMask(OS_IE_V_BLANK);
    if (!(sm64ds_interrupt_state() & 0x80) && (REG_IME & 1)
        && (REG_IE & OS_IE_V_BLANK) && OS_IRQTable[0]) {
        const OSIntrMode saved = OS_DisableInterrupts();
        ++OSi_ThreadInfo.irqDepth;
        OS_IRQTable[0]();
        --OSi_ThreadInfo.irqDepth;
        if (OSi_ThreadInfo.isNeedRescheduling) {
            OSi_ThreadInfo.isNeedRescheduling = 0; OS_RescheduleThread();
        }
        OS_RestoreInterrupts(saved);
    }
    data_0209d4f0 = 0;
    ++data_020a1040.frame;
    sm64ds_native_frame_present(frame);
}
