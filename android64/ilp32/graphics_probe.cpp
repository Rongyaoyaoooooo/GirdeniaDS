#include "types.h"
#include "nitro/fx/fx_cp.h"
#include "nitro/gx/g3imm_cmd.h"
#include "nitro/gx/gx.h"
#include "nitro/gx/g3x.h"
#include "dFdBrightness_c.h"
extern "C" {
int GXi_DmaId = -1; // Native CPU transfers, SDK GX_DMA_NOT_USE.
u16 data_0209d3ac[1];
u32 data_020a4b68;
void G3_LoadMtx43(int *);
void G3_MultMtx33(int *);
void MTX_RotX43_(s32 *, s32, s32);
void MTX_RotY43_(s32 *, s32, s32);
void MTX_Scale43_(s32 *, s32, s32, s32);
}
struct GraphicsResult {
    s32 division, squareRoot, signedDivision, signedRemainder;
    u32 gxInitialized, faderFinished, faderInterpolation, brightnessRegister;
    u32 matrixChecks;
};
extern "C" void sm64ds_graphics_probe(void *context) {
    auto &out = *static_cast<GraphicsResult *>(context);
    out.division = FX_Div(6 * 4096, 2 * 4096);
    out.squareRoot = FX_Sqrt(9 * 4096);
    out.signedDivision = FX_DivS32(-17, 3);
    out.signedRemainder = FX_ModS32(-17, 3);
    G3X_Init();
    out.gxInitialized = 1;
    dFdBrightness_c fader(0);
    fader.SetForwardTime(4, 0);
    for (unsigned i = 0; i < 4; ++i) fader.AdvanceFade();
    out.faderFinished = fader.IsAtEnd();
    out.faderInterpolation = fader.currInterp;
    out.brightnessRegister = REG_MASTER_BRIGHT;
    s32 matrix[12];
    const s32 rotX[12] = {4096,0,0,0,3072,1024,0,-1024,3072,0,0,0};
    const s32 rotY[12] = {3072,0,-1024,0,4096,0,1024,0,3072,0,0,0};
    const s32 scale[12] = {2048,0,0,0,4096,0,0,0,8192,0,0,0};
    MTX_RotX43_(matrix, 1024, 3072);
    bool good = true; for (unsigned i = 0; i < 12; ++i) good &= matrix[i] == rotX[i];
    out.matrixChecks = good;
    MTX_RotY43_(matrix, 1024, 3072);
    good = true; for (unsigned i = 0; i < 12; ++i) good &= matrix[i] == rotY[i];
    out.matrixChecks += good;
    MTX_Scale43_(matrix, 2048, 4096, 8192);
    good = true; for (unsigned i = 0; i < 12; ++i) good &= matrix[i] == scale[i];
    out.matrixChecks += good;
    GX_SetMasterBrightness(0); GXS_SetMasterBrightness(0);
    REG_DISPCNT = 0x10000 | 0x100 | 8;
    REG_CLEAR_COLOR = 31u << 16;
    REG_CLEAR_DEPTH = 0x7fff;
    G3_MtxMode(GX_MTXMODE_PROJECTION); G3_Identity();
    G3_MtxMode(GX_MTXMODE_POSITION_VECTOR); G3_Identity();
    s32 load[12] = {4096,0,0,0,4096,0,0,0,4096,512,0,0};
    s32 multiply[9] = {2048,0,0,0,4096,0,0,0,4096};
    G3_LoadMtx43(load); // Original SDK 48-byte stream.
    G3_MultMtx33(multiply); // Original SDK MI_Copy36B / FIFO mirrors.
    G3_ViewPort(0, 0, 255, 191);
    REG_POLYGON_ATTR = (31u << 16) | (3u << 6);
    *(volatile u32 *)0x040004a8 = 0;
    G3_Color(31);
    G3_Begin(GX_BEGIN_TRIANGLES);
    G3_Vtx(-2048, -2048, 0); G3_Vtx(2048, -2048, 0); G3_Vtx(0, 2048, 0);
    G3_End();
    G3_SwapBuffers(GX_SORTMODE_AUTO, GX_BUFFERMODE_Z);
}
