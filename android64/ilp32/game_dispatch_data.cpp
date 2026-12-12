// Typed native storage for the validated ASMC scalar and particle dispatch
// tables. Original particle logic and draw/matrix functions remain unchanged.
#include "types.h"
#include "nitro/fx/fx.h"
#include "../build/ilp32/particle-dispatch-validated.h"
extern "C" {
void func_0204c24c(int, int);
void func_0204c194(int, int);
void func_0204c0a8(int, int, MtxFx43 *);
void func_0204c0e8(int, int, MtxFx43 *);
}
namespace {
void planeXY(u8 s, u8 t) { func_0204c24c(s, t); }
void planeXZ(u8 s, u8 t) { func_0204c194(s, t); }
void rotateY(int sine, int cosine, void *matrix) { func_0204c0a8(sine, cosine, static_cast<MtxFx43 *>(matrix)); }
void rotateXYZ(int sine, int cosine, void *matrix) { func_0204c0e8(sine, cosine, static_cast<MtxFx43 *>(matrix)); }
}
extern "C" {
int data_02099fb0 = validatedSlot9VoiceCount;
void (*data_02099fb4[2])(u8, u8) = {planeXY, planeXZ};
void (*data_02099fbc[2])(int, int, void *) = {rotateY, rotateXYZ};
}
