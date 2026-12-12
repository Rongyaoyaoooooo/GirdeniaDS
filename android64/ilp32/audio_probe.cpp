#include "Sound.h"
#include "nnsys/snd/player.h"
unsigned char gSoundInitialized = 1, gSoundMuted;
int gCurrentMusicID, gSubSoundID;
void func_020133bc();
int Player_PlaySoundEffect(NNSSndHandle *, int, int);
extern "C" {
u32 sm64ds_audio_activate(u32, u32);
void sm64ds_audio_snapshot(u32);
int func_02051f1c(void *, u32, int);
int func_02051e60(NNSSndHandle *, int, int, int, u32, int);
int func_02051fb4(void *, unsigned int);
int func_0204fa2c(NNSSndHandle *, int);
void func_020132d8();
}
extern "C" void sm64ds_audio_probe(void *context) {
    auto *result = static_cast<u32 *>(context);
    func_020133bc();
    result[10] = !gSoundInitialized && gSoundMuted && gCurrentMusicID == -1 && gSubSoundID == -1;
    for (unsigned group = 0; group < 56; ++group) {
        Sound::LoadGroupAndSetBank(group, 0x20);
        ++result[11];
    }
    Sound::LoadGroupAndSetBank(0, 0x20);
    Sound::LoadGroupAndSetBank(2, 0x20);
    result[12] = !sm64ds_audio_activate(56, 0x20) && !sm64ds_audio_activate(0, 4);
    NNSSndHandle handle = {};
    result[13] += Player_PlaySoundEffect(&handle, 4, 0) == 0;
    result[13] += func_02051f1c(&handle, 2, 0) == 0;
    result[13] += func_02051e60(&handle, -1, 0x20, -1, 3, 0) == 0;
    result[13] += func_02051fb4(&handle, 0) == 0;
    result[14] = func_0204fa2c(&handle, 0) == 0
        && func_0204fa2c(&handle, 8) == 0 && handle.player == 0;
    func_020132d8();
    sm64ds_audio_snapshot((u32)result);
    result[15] = sizeof(void *);
}
