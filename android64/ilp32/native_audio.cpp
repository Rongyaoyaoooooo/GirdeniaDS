// Validate the user's SDAT before enabling the optional native effects mixer.
#include "../build/ilp32/audio-catalog.h"
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <cerrno>
#include <fcntl.h>
#include <unistd.h>
#ifdef SM64DS_COURT
#include <iterator>
#include "rgdds_sdat.inc"
#endif

namespace {
bool ready;
std::uint32_t group = 0xffffffffu, bank = 0xffffffffu;
std::uint32_t activations, validatedEntries, rejected, frames;
}
bool sm64ds_native_audio_open(const char *romPath) {
    if (ready) return false;
    int file = open(romPath, O_RDONLY | O_CLOEXEC);
    if (file < 0) return false;
    std::uint32_t crc = 0xffffffffu, position = 0;
    unsigned char block[4096];
#ifdef SM64DS_COURT
    if (!soundTables(file)) {close(file); return false;}
    samples=static_cast<unsigned char*>(std::malloc(audioBytes));
    if (!samples) {close(file); return false;}
#endif
    while (position < audioBytes) {
        const auto count = audioBytes - position < sizeof(block) ? audioBytes - position : sizeof(block);
        auto bytes = pread(file, block, count, audioRomOffset + position);
        if (bytes < 0 && errno == EINTR) continue;
        if (bytes <= 0) { close(file); return false; }
        for (int i = 0; i < bytes; ++i) {
            crc ^= block[i];
            for (unsigned bit = 0; bit < 8; ++bit)
                crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1)));
        }
#ifdef SM64DS_COURT
        std::memcpy(samples+position,block,bytes);
#endif
        position += static_cast<std::uint32_t>(bytes);
    }
    close(file);
    ready = ~crc == audioCrc;
#ifdef SM64DS_COURT
    if (ready) ready=startSdat();
#endif
    if (ready) std::fprintf(stderr, "[audio] SDAT verified\n");
    return ready;
}
extern "C" std::uint32_t sm64ds_audio_ready() { return ready; }
extern "C" std::uint32_t sm64ds_audio_activate(std::uint32_t nextGroup, std::uint32_t nextBank) {
    if (!ready || nextGroup >= sizeof(audioGroupEntries) / sizeof(audioGroupEntries[0])
        || audioGroupEntries[nextGroup] == 0xffffffffu || nextBank >= sizeof(audioBanks)
        || !audioBanks[nextBank]) return 0;
    group = nextGroup; bank = nextBank; ++activations;
    validatedEntries += audioGroupEntries[group];
    return 1; // Metadata activation, never playback or decoded audio residency.
}
extern "C" void sm64ds_audio_at(unsigned arc,unsigned id,int x,int y,int z) {
#ifdef SM64DS_COURT
    if(ready) {
        int gain,pan;
        if(!soundPosition(arc,id,x,y,z,gain,pan)) return;
        int p=playEffect(arc,id,bank);
        if(p>=2) setSoundPosition(p,arc,id,gain,pan);
    }
#endif
}
extern "C" std::uint32_t sm64ds_audio_reject(std::uint32_t archive, std::uint32_t index) {
#ifdef SM64DS_COURT
    if (ready) playEffect(archive,index,bank);
#endif
    // No SDK player handle is allocated for a one-shot effect.
    ++rejected;
    return 0;
}
extern "C" std::uint32_t sm64ds_audio_hold(unsigned handle,unsigned archive,unsigned index,int x,int y,int z) {
#ifdef SM64DS_COURT
    if(ready) return holdSound(handle,archive,index,bank,x,y,z);
#endif
    return 0;
}
#ifdef SM64DS_COURT
// Menu requests are refreshed every frame. Keep native tokens out of
// the SDK handle array, whose entries are 32-bit pointers to SDK players.
extern "C" int rg_menu_loop(int index,int id,int value,int pitch) {
    static unsigned tokens[4]={};
    if(!ready || index>=4) return 0;
    if(index<0) {
        for(int i=0;i<4;i++) rg_menu_loop(i,-1,0,0);
        return 0;
    }
    auto &token=tokens[index];
    int p=token&15;
    bool live=p>=2 && slots[p].token==token && sd_seq_active(p);
    if(id==-2) return live;
    if(id<0) {
        if(live) sd_seq_stop(p);
        token=0;
        return 0;
    }
    token=holdSound(token,2,id,bank,0,0,0,index==1 ? 127 : std::clamp(value,0,127));
    if(!token) return 0;
    p=token&15;
    if(index==1) {
        sd_seq_set_track_mod(p,15,0x1a,value);
        sd_seq_set_track_mod(p,15,0x19,pitch);
    } else if(index!=3) sd_seq_set_track_pitch(p,15,pitch);
    return 1;
}
// The ILP32 wrappers receive a game-side Vector3 pointer, not a native
// pointer-sized parameter. Copy the coordinates before returning to gameplay.
static unsigned holdMovement(unsigned handle,unsigned arc,unsigned id,unsigned position,int speedGain=127) {
    if(!ready) return 0;
    int v[3]={};
    if(position) std::memcpy(v,reinterpret_cast<const void*>(std::uintptr_t(position)),sizeof(v));
    return holdSound(handle,arc,id,bank,v[0]>>12,v[1]>>12,v[2]>>12,speedGain);
}
// ILP32 movement wrappers. The original functions registered the effect as a
// one-shot and waited for the NNS heap to stop it. That heap is not running.
extern "C" unsigned __wrap_func_0201226c(unsigned handle,unsigned arc,unsigned id,
                                         unsigned position,int speed,int /*fade*/) {
    const int gain=24+std::clamp(speed>>12,0,40)*103/40;
    return holdMovement(handle,arc,id,position,gain);
}
extern "C" unsigned __wrap_func_02012194(unsigned handle,unsigned arc,unsigned id,
                                         int mask,int pitch,unsigned position,int /*fade*/) {
    const unsigned token=holdMovement(handle,arc,id,position);
    if(token) sd_seq_set_track_pitch(token&15,mask,pitch);
    return token;
}
#endif
extern "C" void sm64ds_audio_frame() { ++frames; }
extern "C" void sm64ds_audio_snapshot(std::uint32_t output) {
    const std::uint32_t values[] = {ready, 0, group, bank, activations, validatedEntries, rejected,
                                  frames, audioFileCount, audioBytes};
    std::memcpy(reinterpret_cast<void *>(static_cast<std::uintptr_t>(output)), values, sizeof(values));
}
