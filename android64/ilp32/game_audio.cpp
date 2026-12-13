// Selected Sound/NitroSystem device boundaries for the initial native port.
// The unmodified game still owns its music-layer requests and UI behavior.
// This device validates group/bank metadata but never creates a playing handle.
#include "Sound.h"
#include "nnsys/snd/player.h"
extern "C" {
void sm64ds_audio_at(u32,u32,int,int,int);
u32 sm64ds_audio_ready();
u32 sm64ds_audio_activate(u32, u32);
u32 sm64ds_audio_reject(u32, u32);
u32 sm64ds_audio_hold(u32,u32,u32,int,int,int);
void sm64ds_audio_frame();
[[noreturn]] void sm64ds_platform_panic(u32);
}
extern unsigned char gSoundInitialized, gSoundMuted;
extern int gCurrentMusicID, gSubSoundID;
extern const unsigned char data_02075250[8];
static unsigned currentGroup, currentBank = 0x20;
static void requireEmpty(const NNSSndHandle *handle) {
    // A live SDK player here means somebody bypassed the silent device.
    if (handle && handle->player) sm64ds_platform_panic(804);
}
void func_020133bc() {
    if (!sm64ds_audio_ready() || !sm64ds_audio_activate(1, 0x20)) sm64ds_platform_panic(800);
    currentGroup = 1; currentBank = 0x20;
    gSoundInitialized = 0; // Hardware playback has deliberately not initialized.
    gSoundMuted = 1;
    gCurrentMusicID = gSubSoundID = -1;
}
namespace Sound {
void LoadGroupAndSetBank(int group, int bank) {
    if (!sm64ds_audio_activate(group, bank)) sm64ds_platform_panic(801);
    currentGroup = group; currentBank = bank;
}
void Play(u32 archive, u32 index, const Vector3 &pos) {
    sm64ds_audio_at(archive,index,pos.x>>12,pos.y>>12,pos.z>>12);
}
int PlayLong(u32 handle, u32 archive, u32 index, const Vector3 &pos, s16) {
    return sm64ds_audio_hold(handle,archive,index,pos.x>>12,pos.y>>12,pos.z>>12);
}
u32 PlayCharVoice(u32 character, u32 sound, const Vector3 &pos) {
    if (character >= 8) return 0;
    Play(1, sound + data_02075250[character], pos);
    return 0;
}
}
int Player_PlaySoundEffect(NNSSndHandle *handle, int archive, int index) {
    requireEmpty(handle);
    // NitroSystem returns 0 when no player/sequence starts. The BOOT caller
    // ignores this result; callers that test it must observe playback failure.
    return sm64ds_audio_reject(archive, index);
}
int Sound_PlayIfNotActive(int handle, int archive, int index, short) {
    return sm64ds_audio_hold(handle,archive,index,0,0,0);
}
extern "C" void func_020132d8() { sm64ds_audio_frame(); }
extern "C" int func_02051f1c(void *handle, u32 archive, int index) {
    requireEmpty(static_cast<NNSSndHandle *>(handle)); return sm64ds_audio_reject(archive, index);
}
extern "C" int func_02051e60(NNSSndHandle *handle, int, int, int, u32 archive, int index) {
    requireEmpty(handle); return sm64ds_audio_reject(archive, index);
}
extern "C" int func_02051fb4(void *handle, unsigned int sequence) {
    requireEmpty(static_cast<NNSSndHandle *>(handle)); return sm64ds_audio_reject(0xffffffffu, sequence);
}
extern "C" int func_0204fa2c(NNSSndHandle *handle, int) {
    // Stop requests cannot leave a pending ARM7 command: this device never
    // starts a sequence. The original wrapper is declared int but tail-calls
    // a void function without returning; externalize it before optimization.
    if (!handle) sm64ds_platform_panic(805);
    requireEmpty(handle);
    return 0;
}
