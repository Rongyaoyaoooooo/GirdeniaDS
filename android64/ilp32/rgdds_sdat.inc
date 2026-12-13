// Drive the port's native sequence engine from the verified cartridge image.
// The ARM64 worker owns this copy of the SDAT and its pointer-sized wave links.
#include "../../port/hal/sdat/sdat.h"
#include "../build/ilp32/audio-tables.h"
#include <algorithm>
#include <cstdlib>
#include <cmath>
extern "C" {
unsigned char port_arm7_attack_table[19], port_arm7_scan_order[16];
int sm64ds_current_score();
extern std::uint32_t gRunningKuppaScript;
extern std::int8_t gCurrentSublevel;
extern unsigned data_02099fa8,data_02099fac;
std::uint32_t sm64ds_active_scene();
}
extern int gSubSoundID, gMusicVolume, gSubVolume;
int out_volume_pct() { return 100; }
namespace {
unsigned char *samples;
unsigned rendered;
unsigned u16(const sd_u8 *p) { return p[0] | (p[1]<<8); }
unsigned u32(const sd_u8 *p) { return u16(p) | (u16(p+2)<<16); }

bool soundTables(int fd) {
    unsigned char t[35];
    if(pread(fd,t,sizeof(t),tableOffset)!=sizeof(t)) return false;
    unsigned crc=~0u;
    for(auto byte:t) {
        crc^=byte;
        for(int b=0;b<8;b++) crc=(crc>>1)^(0xedb88320u & (0u-(crc&1)));
    }
    if(~crc!=tableCrc) return false;
    std::memcpy(port_arm7_scan_order,t,16);
    std::memcpy(port_arm7_attack_table,t+16,19);
    return true;
}
bool startSdat() {
    g_sdat.base=samples;
    g_sdat.size=audioBytes;
    g_sdat.info=samples+u32(samples+0x18);
    g_sdat.fat=samples+u32(samples+0x20);
    g_sdat.fatCount=u32(g_sdat.fat+8);
    if(g_sdat.fatCount!=audioFileCount || memcmp(g_sdat.info,"INFO",4) ||
       memcmp(g_sdat.fat,"FAT ",4)) return false;
    g_sdat_audio_quality=[](){return 1;};
    sd_mix_reset();
    sd_seq_reset();
    return sd_mix_rate()==48000;
}
sd_u8 *fileFor(int kind, unsigned id) {
    auto entry=sdat_info_entry(kind,id);
    return entry ? sdat_file(u16(entry)) : nullptr;
}
struct Slot {
    int archive,id,bank,group,priority;
    unsigned start,last,notes;
    bool sustained;
    unsigned token,renewals,scene;
    int level;
    unsigned positionTick;
    int positionGain=-1,positionPan=64;
    bool inScene(unsigned current) const {
        return scene==current && level==gCurrentSublevel;
    }
};
Slot slots[16]{};
bool launch(int p,int arc,int id,const sd_u8 *data,const sd_u8 *entry,int bank,bool held) {
    auto instruments=fileFor(SDAT_REC_BANK,bank);
    if(!instruments || !data) {
        std::fprintf(stderr,"[sound] missing bank=%d archive=%d id=%d\n",bank,arc,id);
        return false;
    }
    sdat_link_bank_waves(instruments);
    if(!sd_seq_start(p,data+u32(data+0x18),arc<0 ? 0 : u32(entry),instruments)) return false;
    slots[p]={arc,id,bank,entry[9],entry[8],rendered,rendered,0,held};
    slots[p].scene=sm64ds_active_scene();
    slots[p].level=gCurrentSublevel;
    sd_seq_set_priority(p,entry[7]);
    sd_seq_set_volume_db10(p,sd_cnv_vol(entry[6]));
    return true;
}
int playEffect(unsigned arc,unsigned id,unsigned sceneBank,bool held=false) {
    if(arc>4) return -1;
    // Do not play an off-camera actor at full volume during the letter.
    if(arc==1 && id==235 && gCurrentSublevel==1 && gRunningKuppaScript) return -1;
    auto file=fileFor(SDAT_REC_SEQARC,arc);
    if(!file || id>=u32(file+0x1c)) return -1;
    auto entry=file+0x20+12*id;
    if(u32(entry)==~0u) return -1;
    const int bank=arc==3 ? sceneBank : u16(entry+4);
    const int group=entry[9];
    // Level-type actors must refresh the sound. This also catches callers
    // that enter through a generic player instead of the long-sound API.
    if(group==3 || group==10) held=true;
    auto player=sdat_info_entry(SDAT_REC_PLAYER,group);
    const int limit=player ? player[0] : 1;

    const unsigned scene=sm64ds_active_scene();
    int free=-1,local=-1,global=-1,count=0;
    auto weaker=[](int p,int q) {
        return q<0 || slots[p].priority<slots[q].priority ||
            (slots[p].priority==slots[q].priority && slots[p].start<slots[q].start);
    };
    for(int p=2;p<16;p++) {
        if(!sd_seq_active(p)) { if(free<0) free=p; continue; }
        auto &s=slots[p];
        // Retire an old loop before the first request in a new scene.
        if(s.sustained && !s.inScene(scene)) {
            sd_seq_stop(p);
            if(free<0) free=p;
            continue;
        }
        if(s.inScene(scene) && s.archive==int(arc) && s.id==int(id) && s.bank==bank) {
            if(s.sustained==held && (held || s.start==rendered)) {s.last=rendered;return p;}
        }
        if(s.group==group) { ++count; if(weaker(p,local)) local=p; }
        if(weaker(p,global)) global=p;
    }
    const int p=count>=limit ? local : free>=0 ? free : global;
    if(p<0 || (sd_seq_active(p) && slots[p].priority>entry[8])) return -1;
    if(!launch(p,arc,id,file,entry,bank,held)) return -1;
    std::fprintf(stderr,"[sfx] f=%u archive=%u id=%u bank=%d slot=%d group=%d\n",rendered,arc,id,bank,p,group);
    return p;
}

// Sound2: camera-space positions are in model units. Reject distant
// sources before allocating a voice, so they cannot evict nearby sounds.
bool soundPosition(unsigned arc,unsigned id,int x,int y,int z,int &gain,int &pan) {
    int near=data_02099fa8,far=data_02099fac,minimum=0;
    if(near<0 || far<=near){near=90;far=550;}
    bool ambient=false;
    if(arc==3) {
        if(id==129){near=100;far=1200;ambient=true;}
        else if(id>=256 && id<=259){near=1000;far=2236;ambient=true;}
        else if(id==397){near=20;far=500;minimum=30;}
        else if(id==75 || id==76){near=200;far=900;minimum=40;}
        else if(id==153 || id==154)far=900;
        else if(id==40)minimum=120;
    } else if(arc==1 && (id==42 || id==43)){near=200;far=1100;}
    const int dist=int(std::sqrt(double(x)*x+4.0*y*y+double(z)*z));
    if(dist>=far)return false;
    gain=dist<=near ? 127 : minimum+(127-minimum)*(far-dist)/(far-near);
    pan=std::clamp(64+(ambient ? (x>>4) : x/2),0,127);
    return gain>0;
}
void setSoundPosition(int p,unsigned arc,unsigned id,int gain,int pan) {
    // Several emitters may share a single voice. Resolve their gain and
    // stereo position together once per audio tick, independent of order.
    auto &s=slots[p];
    if(s.positionTick==rendered && s.positionGain>=0) {
        if(gain<s.positionGain) return;
        if(gain==s.positionGain) {
            int old=std::abs(s.positionPan-64),next=std::abs(pan-64);
            if(next>old || (next==old && pan>=s.positionPan)) return;
        }
    }
    s.positionTick=rendered;
    s.positionGain=gain;
    s.positionPan=pan;
    auto file=fileFor(SDAT_REC_SEQARC,arc);
    sd_seq_set_volume_db10(p,sd_cnv_vol(file[0x20+12*id+6])+sd_cnv_vol(gain));
    sd_seq_set_pan(p,pan);
}
// Preserve the original refresh-until-released contract without exposing
// a native pointer to the 32-bit game. The low nibble names the slot.
unsigned holdSound(unsigned handle,unsigned arc,unsigned id,unsigned bank,int x,int y,int z,int speedGain=127) {
    static unsigned serial=0;
    int p=handle&15;
    int gain=127,pan=64;
    if(!soundPosition(arc,id,x,y,z,gain,pan))return 0;
    if(!handle || p<2 || slots[p].token!=handle || !sd_seq_active(p) ||
       !slots[p].inScene(sm64ds_active_scene()) ||
       slots[p].archive!=int(arc) || slots[p].id!=int(id) ||
       (arc==3 && slots[p].bank!=int(bank))) {
        p=playEffect(arc,id,bank,true);
        if(p<0) return 0;
        if(!slots[p].token) slots[p].token=((++serial&0x07ffffffu)<<4)|p;
    } else ++slots[p].renewals;
    slots[p].last=rendered;
    setSoundPosition(p,arc,id,gain*speedGain/127,pan);
    return slots[p].token;
}
void song(int p,int id,int volume) {
    static int previous[2]={-2,-2}, gain[2];
    if(id!=previous[p]) {
        previous[p]=id;
        sd_seq_stop(p);
        std::fprintf(stderr,"[%s] f=%u id=%d\n",p ? "sub":"music",rendered,id);
        if(id<0) return;
        auto entry=sdat_info_entry(SDAT_REC_SEQ,id);
        if(!entry || !launch(p,-1,id,fileFor(SDAT_REC_SEQ,id),entry,u16(entry+4),false)) return;
        gain[p]=sd_cnv_vol(entry[6]);
    }
    if(id>=0 && sd_seq_active(p))
        sd_seq_set_volume_db10(p,gain[p]+sd_cnv_vol(std::clamp(volume>>12,0,127)));
}
}

void rgdds_note_started(int p,int track,int program,int key,int wave) {
    auto &s=slots[p];
    ++s.notes;
    if(p<2) {
        if(s.notes==1 || s.notes%256==0)
            std::fprintf(stderr,"[bgm] f=%u id=%d slot=%d notes=%u\n",rendered,s.id,p,s.notes);
    } else if(track==0 && ((s.archive==1 && s.id==261) || (s.archive==2 && (s.id==6 || s.id==7)) || s.notes==1)) {
        std::fprintf(stderr,"[note] f=%u archive=%d id=%d program=%d key=%d wave=%d\n",
                     rendered,s.archive,s.id,program,key,wave);
    }
}

// Original short confirmation tone, synthesized locally. No sampled audio.
#include <array>
static const auto cameraTurn = [] {
    std::array<short, 4320> tone{};
    for (int i=0; i<int(tone.size()); ++i) {
        const int phase = i % 60;
        const int tri = (phase < 30 ? phase : 60 - phase) - 15;
        const int gain = (i < 240 ? i * 17 : 4320 - i);
        tone[i] = short(tri * gain / 24);
    }
    return tone;
}();
namespace {
unsigned turnPos=std::size(cameraTurn);
int turnLevel;
int fadeFrom;
}
void rg_turn_sound() {
    fadeFrom=turnPos<std::size(cameraTurn) ? cameraTurn[turnPos] : 0;
    turnPos=0;
    turnLevel=gCurrentSublevel;
    std::fprintf(stderr,"[camera-turn] f=%u samples=%zu\n",rendered,std::size(cameraTurn));
}

void sm64ds_mix_frame(std::int16_t *out) {
    song(0,sm64ds_current_score(),gMusicVolume);
    song(1,gSubSoundID,gSubVolume);
    const auto scene=sm64ds_active_scene();
    const unsigned before=sd_seq_player_mask();
    for(int p=2;p<16;p++)
        if((before&(1u<<p)) && slots[p].sustained) {
            auto &s=slots[p];
            const bool changed=!s.inScene(scene);
            if(changed || rendered-s.last>2) {
                std::fprintf(stderr,"[loop-stop] f=%u archive=%d id=%d reason=%s age=%u\n",
                    rendered,s.archive,s.id,changed ? "scene" : "expired",rendered-s.last);
                sd_seq_stop(p);
            }
        }
    sd_mix_render(out,800);
    if (turnPos<std::size(cameraTurn)) {
        if (scene!=3 || turnLevel!=gCurrentSublevel) turnPos=std::size(cameraTurn);
        int peak=0;
        for (int i=0;i<800 && turnPos<std::size(cameraTurn);++i,++turnPos) {
            int v=cameraTurn[turnPos];
            if (turnPos<96) v+=fadeFrom*(96-int(turnPos))/96;
            peak=std::max(peak,std::abs(v));
            for (int c=2*i;c<2*i+2;++c)
                out[c]=std::clamp(int(out[c])+v,-32768,32767);
        }
        if (turnPos==800) std::fprintf(stderr,"[camera-mix] f=%u peak=%d\n",rendered,peak);
    }
    const unsigned ended=before & ~sd_seq_player_mask();
    for(int p=0;p<16;p++) if(ended&(1u<<p)) {
        const auto &s=slots[p];
        std::fprintf(stderr,"[sound-end] f=%u archive=%d id=%d notes=%u ticks=%u renewals=%u\n",
            rendered,s.archive,s.id,s.notes,rendered+1-s.start,s.renewals);
    }
    ++rendered;
    if(rendered%60==0) {
        int peak=0;
        for(int i=0;i<1600;i++) peak=std::max(peak,std::abs(int(out[i])));
        std::fprintf(stderr,"[pcm] f=%u peak=%d music=%d sub=%d\n",rendered,peak,gMusicVolume>>12,gSubVolume>>12);
    }
}
