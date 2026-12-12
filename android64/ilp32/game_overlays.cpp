// Cartridge overlays are native code in the executable. Loading activates their
// data and lifetime; it never copies ARM instructions into executable memory.
#include "CapIconMgr.h"
#include "nitro/fs/overlay.h"
#include "nitro/mi/memory.h"
extern "C" {
struct OverlaySlot { u32 id, start, size; };
OverlaySlot data_0209d3c4[12];
// The remainder of overlay 1's original BSS has no current source consumers.
// Own it explicitly so later consumers cannot alias another overlay's address.
u32 data_ov001_020ad640;
u8 data_ov001_020ad644[28];
extern const u8 sm64ds_ov001_initial[], sm64ds_ov001_initial_end[];
extern u8 sm64ds_ov001_data[];
struct NativeResetRecord { void *target; const void *initial; u32 bytes; };
extern const NativeResetRecord sm64ds_title_reset_records[], sm64ds_title_reset_records_end[];
extern u8 sm64ds_ov007_bss[], sm64ds_ov007_bss_end[];
extern void *data_ov007_0210342c;
extern s32 data_ov007_02103260;
u32 sm64ds_overlay_metadata(u32 id, u32 destination);
void sm64ds_overlay_event(u32 id, u32 unload, u32 result);
[[noreturn]] void sm64ds_platform_panic(u32 code);
static bool initialized;
// Only linked by the separate courtyard diagnostic executable.
#ifdef SM64DS_COURTYARD
u32 sm64ds_court_has(u32);
u32 sm64ds_court_activate(u32);
u32 sm64ds_court_release(u32);
#endif

static void resetModuleOne() {
    MI_CpuCopy8(sm64ds_ov001_initial, sm64ds_ov001_data,
                (u32)sm64ds_ov001_initial_end - (u32)sm64ds_ov001_initial);
    gCapIconFlashTimer = gCapIconDispatchLocked = 0;
    for (unsigned i = 0; i < 3; ++i) {
        gCapIconRequestFlags[i] = gCapIconDispatchFlags[i] = 0;
        gCapIconListHeads[i] = 0;
    }
    for (unsigned i = 0; i < 4; ++i) gCapIconCounts[i] = 0;
    data_ov001_020ad640 = 0;
    for (unsigned i = 0; i < sizeof(data_ov001_020ad644); ++i) data_ov001_020ad644[i] = 0;
}
static void resetModuleSeven() {
    for (auto record = sm64ds_title_reset_records; record != sm64ds_title_reset_records_end; ++record)
        MI_CpuCopy8(record->initial, record->target, record->bytes);
    MI_CpuClear8(sm64ds_ov007_bss, (u32)sm64ds_ov007_bss_end - (u32)sm64ds_ov007_bss);
    data_ov007_02103260 = -1;
}
void sm64ds_game_overlays_init() {
    if (initialized) return;
    for (auto &slot : data_0209d3c4) { slot.id = ~0u; slot.start = slot.size = 0; }
    initialized = true;
}
// Status values are also exposed for diagnostic tests, avoiding a test-only
// replacement of the production loader. 0 success; 1 unavailable; 2 metadata;
// 3 occupied RAM range; 4 slots exhausted; 5 not loaded; 6 live objects.
u32 sm64ds_overlay_supported(u32 id) {
    if (id == 0 || id == 1 || id == 7) return 1;
#ifdef SM64DS_COURTYARD
    return sm64ds_court_has(id);
#else
    return 0;
#endif
}
u32 sm64ds_overlay_try_load(u32 id) {
    sm64ds_game_overlays_init();
    if (!sm64ds_overlay_supported(id)) return 1;
    u32 words[8];
    if (!sm64ds_overlay_metadata(id, (u32)words) || words[0] != id) return 2;
    OverlaySlot *free = 0;
    const u32 start = words[1], bytes = words[2] + words[3];
    for (auto &slot : data_0209d3c4) {
        if (slot.id == ~0u) { if (!free) free = &slot; }
        else if (slot.start + slot.size > start && start + bytes > slot.start) return 3;
    }
    if (!free) return 4;
    // Module 0 has only source-compiled string literals and the immutable asset
    // path pointer table. Module 1's source vtables are already relocated by the
    // native linker. Both cartridge ctor vectors contain only a zero sentinel.
    if (id == 1) resetModuleOne();
    if (id == 7) resetModuleSeven();
#ifdef SM64DS_COURTYARD
    if (id != 0 && id != 1 && id != 7) {
        if (u32 error = sm64ds_court_activate(id)) return error;
    }
#endif
    free->id = id; free->start = start; free->size = bytes;
    return 0;
}
u32 sm64ds_overlay_try_unload(u32 id) {
    sm64ds_game_overlays_init();
    for (auto &slot : data_0209d3c4) {
        if (slot.id != id) continue;
#ifdef SM64DS_COURTYARD
        if (id != 0 && id != 1 && id != 7) {
            if (u32 error = sm64ds_court_release(id)) return error;
        }
#endif
        if (id == 1) {
            for (unsigned i = 0; i < 3; ++i) if (gCapIconListHeads[i]) return 6;
            resetModuleOne();
        }
        if (id == 7) {
            if (data_ov007_0210342c) return 6;
            resetModuleSeven();
        }
        slot.id = ~0u; slot.start = slot.size = 0;
        return 0;
    }
    return 5;
}
void LoadOverlay(int id) {
    const u32 result = sm64ds_overlay_try_load(id);
    sm64ds_overlay_event(id, 0, result);
    if (result) sm64ds_platform_panic(800 + result * 128 + (u32)id);
}
void UnloadOverlay(int id) {
    const u32 result = sm64ds_overlay_try_unload(id);
    sm64ds_overlay_event(id, 1, result);
    if (result) sm64ds_platform_panic(1800 + result * 128 + (u32)id);
}
// The game's optional-unload helper must not enter the SDK ARM-image poisoner.
void func_02017e94(int id) {
    const u32 result = sm64ds_overlay_try_unload(id);
    if (result == 5) return;
    sm64ds_overlay_event(id, 1, result);
    if (result) sm64ds_platform_panic(2800 + result * 128 + (u32)id);
}
int func_02018c00(FSOverlayInfo *info, int target, int id) {
    if (!info || target != MI_PROCESSOR_ARM9 || !sm64ds_overlay_metadata(id, (u32)&info->header)) return 0;
    info->target = target;
    return 1;
}
}
