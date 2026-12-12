// Voice and short-effect backend for the ARM64 worker. The validated private
// SDAT stays on device. Neither the generated index nor the APK holds wave data.
#include <algorithm>
#include <cstdlib>
extern "C" int sm64ds_current_score();
extern "C" std::uint32_t gRunningKuppaScript;
extern "C" std::int8_t gCurrentSublevel;
extern int gSubSoundID;
extern int gMusicVolume, gSubVolume;
namespace {
struct Effect {
    unsigned archive, index, bank, delay, length, offset, bytes, encoding, hz, gain;
};
#include "../build/ilp32/effect-index.h"
struct Voice {
    const Effect *effect;
    unsigned delay, age, end;
    std::uint64_t cursor;
    int position, level, step;
};
static Voice voices[24];
static unsigned char *samples;
static unsigned scheduled, rendered, activeFrames;
static int decode(Voice &v, int sample) {
    const auto &e=*v.effect;
    const auto *data=samples+e.offset;
    if (e.encoding==1)
        return static_cast<std::int16_t>(data[sample*2] | data[sample*2+1]<<8);
    // Nitro IMA ADPCM, low nibble first, with predictor and index in the header.
    static constexpr int scale[]={
        7,8,9,10,11,12,13,14,16,17,19,21,23,25,28,31,34,37,41,45,50,55,60,66,
        73,80,88,97,107,118,130,143,157,173,190,209,230,253,279,307,337,371,
        408,449,494,544,598,658,724,796,876,963,1060,1166,1282,1411,1552,
        1707,1878,2066,2272,2499,2749,3024,3327,3660,4026,4428,4871,5358,
        5894,6484,7132,7845,8630,9493,10442,11487,12635,13899,15289,16818,
        18500,20350,22385,24623,27086,29794,32767};
    static constexpr int index[]={-1,-1,-1,-1,2,4,6,8};
    while(v.position<sample) {
        const int i=v.position++;
        int c=(data[4+i/2]>>((i&1)*4))&15;
        int s=scale[v.step], delta=s>>3;
        if(c&1) delta+=s>>2;
        if(c&2) delta+=s>>1;
        if(c&4) delta+=s;
        v.level=std::clamp(v.level+((c&8)?-delta:delta),-32767,32767);
        v.step=std::clamp(v.step+index[c&7],0,88);
    }
    return v.level;
}
static void playEffect(unsigned archive, unsigned id, unsigned bank) {
    if(!samples || archive>4 || id>514) return;
    // The one-shot backend has no camera-distance attenuation. Keep the
    // sleeping roof actor silent while the courtyard intro owns the camera.
    if(archive==1 && id==235 && gCurrentSublevel==1 && gRunningKuppaScript) return;
    static unsigned recent[5][515];
    auto &last=recent[archive][id];
    if(last && rendered+1-last<5) return;
    last=rendered+1;
    unsigned before=scheduled;
    const unsigned key=archive*1024+id;
    auto p=std::lower_bound(std::begin(effects), std::end(effects),key,
        [](const Effect &a,unsigned k){return a.archive*1024+a.index<k;});
    for(;p!=std::end(effects) && p->archive==archive && p->index==id;++p) {
        if((p->bank && p->bank!=bank) || p->offset>=audioBytes || p->bytes>audioBytes-p->offset || p->bytes<8) continue;
        for(auto &v:voices) if(!v.effect) {
            auto data=samples+p->offset;
            const auto limit=p->encoding==2 ? (p->bytes-4)*2+1 : p->bytes/2;
            unsigned end=static_cast<unsigned>(static_cast<std::uint64_t>(limit)*24000/p->hz);
            if(p->length) end=std::min(end,p->length+240);
            if(!end) break;
            v={p,p->delay,0,end,0,0,static_cast<short>(data[0]|data[1]<<8),std::min(88,int(data[2]))};
            ++scheduled;
            break;
        }
    }
    if(before!=scheduled && before<160)
        std::fprintf(stderr,"[sfx] f=%u archive=%u id=%u bank=%u notes=%u\n",rendered,archive,id,bank,scheduled-before);
}
#include "music_mixer.inc"
}
void sm64ds_mix_frame(std::int16_t *out) {
    static int previous=-2;
    static int sub=-2;
    if(sub!=gSubSoundID) {
        sub=gSubSoundID;
        fanfare.changeSong(sub);
        std::fprintf(stderr,"[sub] f=%u id=%d\n",rendered,sub);
    }
    const int current=sm64ds_current_score();
    if(previous!=current) {
        previous=current;
        background.changeSong(previous);
        std::fprintf(stderr,"[music] f=%u id=%d\n",rendered,previous);
    }
    int mix[400]={};
    background.mixSong(mix, std::clamp(gMusicVolume>>12,0,127));
    fanfare.mixSong(mix, std::clamp(gSubVolume>>12,0,127));
    for(auto &v:voices) if(v.effect) {
        const Effect &e=*v.effect;
        for(int j=0;j<400;++j) {
            if(v.delay) { --v.delay; continue; }
            const int value=decode(v,static_cast<int>(v.cursor/24000));
            const int fade=std::min({160u,v.age+1,v.end-v.age});
            mix[j]+=value*static_cast<int>(e.gain)*fade/(160*340);
            v.cursor+=e.hz;
            if(++v.age>=v.end) {
                if(e.archive==1 && e.index==261)
                    std::fprintf(stderr,"[letter] start=%u samples=%u done=%u\n",e.delay,v.age,rendered);
                v.effect=nullptr;
                break;
            }
        }
    }
    int peak=0;
    for(int i=0;i<400;++i) {
        out[i]=std::clamp(mix[i],-32767,32767);
        peak=std::max(peak,std::abs(int(out[i])));
    }
    ++rendered;
    if(peak && ++activeFrames%60==1)
        std::fprintf(stderr,"[pcm] f=%u active=%u peak=%d notes=%u\n",rendered,activeFrames,peak,scheduled);
}
