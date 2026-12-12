// Exercises the production native module loader, including its refusal paths.
#include "CapIconMgr.h"
extern "C" {
struct OverlaySlot { u32 id, start, size; };
extern OverlaySlot data_0209d3c4[12];
extern u32 data_ov001_020ad640;
extern u8 data_ov001_020ad644[28];
extern const u8 sm64ds_ov001_initial[], sm64ds_ov001_initial_end[];
extern u8 sm64ds_ov001_data[];
extern const u32 sm64ds_ov001_image_bytes;
extern int OVERLAY_0_ID, OVERLAY_1_ID, OVERLAY_7_ID;
void LoadOverlay(int);
void UnloadOverlay(int);
void sm64ds_game_overlays_init();
u32 sm64ds_overlay_try_load(u32);
u32 sm64ds_overlay_try_unload(u32);
u32 sm64ds_overlay_metadata(u32, u32);
u32 sm64ds_overlay_id_check(u32, u32, u32);
void sm64ds_overlay_probe(void *out) {
    u32 *result = static_cast<u32 *>(out);
    sm64ds_game_overlays_init();
    unsigned checks = 0;
    // Check across the reviewed integer bridge: the frontend may otherwise
    // constant-fold a comparison of an object's address against null.
    checks += sm64ds_overlay_id_check((u32)&OVERLAY_0_ID, (u32)&OVERLAY_1_ID, (u32)&OVERLAY_7_ID);
    checks += data_0209d3c4[0].id == ~0u && data_0209d3c4[11].id == ~0u;
    LoadOverlay((int)&OVERLAY_0_ID);
    checks += data_0209d3c4[0].id == 0 && data_0209d3c4[0].start == 0x020b5660
        && data_0209d3c4[0].size == 0x15100;
    checks += sm64ds_overlay_try_load(1) == 3;
    UnloadOverlay((int)&OVERLAY_0_ID);
    checks += data_0209d3c4[0].id == ~0u;
    gCapIconFlashTimer = 99; gCapIconDispatchLocked = 1;
    for (unsigned i = 0; i < 3; ++i) gCapIconRequestFlags[i] = gCapIconDispatchFlags[i] = 255;
    for (unsigned i = 0; i < 4; ++i) gCapIconCounts[i] = 255;
    data_ov001_020ad640 = 0x12345678;
    data_ov001_020ad644[27] = 255;
    const u32 imageBytes = sm64ds_ov001_image_bytes;
    sm64ds_ov001_data[0] ^= 255;
    LoadOverlay((int)&OVERLAY_1_ID);
    bool identical = true;
    for (u32 i = 0; i < imageBytes; ++i) identical &= sm64ds_ov001_data[i] == sm64ds_ov001_initial[i];
    checks += identical;
    checks += data_0209d3c4[0].id == 1 && data_0209d3c4[0].size == 0x30e0;
    checks += !gCapIconFlashTimer && !gCapIconDispatchLocked && !gCapIconRequestFlags[2]
        && !gCapIconDispatchFlags[1] && !gCapIconCounts[3]
        && !data_ov001_020ad640 && !data_ov001_020ad644[27];
    gCapIconListHeads[1] = reinterpret_cast<dCapIcon_c *>(1);
    checks += sm64ds_overlay_try_unload(1) == 6 && data_0209d3c4[0].id == 1;
    gCapIconListHeads[1] = 0;
    gCapIconCounts[0] = 5;
    UnloadOverlay(1);
    sm64ds_ov001_data[imageBytes - 1] ^= 255;
    LoadOverlay(1);
    checks += !gCapIconCounts[0];
    identical = true;
    for (u32 i = 0; i < imageBytes; ++i) identical &= sm64ds_ov001_data[i] == sm64ds_ov001_initial[i];
    checks += identical;
    UnloadOverlay(1);
    checks += sm64ds_overlay_try_load(7) == 1 && data_0209d3c4[0].id == ~0u;
    checks += sm64ds_overlay_try_unload(7) == 5;
    u32 metadata[8];
    checks += sm64ds_overlay_metadata(103, (u32)metadata) == 0;
    result[0] = checks; result[1] = sizeof(void *); result[2] = sizeof(OverlaySlot);
    result[3] = (u32)sm64ds_ov001_data; result[4] = imageBytes;
}
}
