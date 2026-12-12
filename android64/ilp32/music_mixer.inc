// SSEQ timing is in output samples. Music has its own polyphony budget so
// repeated footsteps and enemy noises cannot cut off sustained notes.
struct Song { unsigned id, begin, end, loop, length; };
#include "../build/ilp32/music-index.h"
struct MusicLayer {
const Song *song;
Voice music[24];
unsigned sampleTime, eventIndex, started;
bool peakLogged;
void changeSong(int id) {
    song=nullptr;
    peakLogged=false;
    for(auto &v:music) v={};
    for(const auto &s:songs) if(int(s.id)==id && samples) {
        song=&s;
        sampleTime=started=0;
        eventIndex=s.begin;
    }
}
static void rewindWave(Voice &v) {
    const auto *p=samples+v.effect->offset;
    v.position=0;
    v.level=static_cast<short>(p[0]|p[1]<<8);
    v.step=std::min(88,int(p[2]));
}
void mixSong(int *mix, int gain) {
    if(!song) return;
    int peak=0;
    for(unsigned j=0;j<400;++j) {
        if(song->length && sampleTime==song->length) {
            sampleTime=song->loop;
            eventIndex=std::lower_bound(score+song->begin,score+song->end,sampleTime,
                [](const Effect &e,unsigned t){return e.delay<t;})-score;
        }
        while(eventIndex<song->end && score[eventIndex].delay==sampleTime) {
            const auto &e=score[eventIndex++];
            if(!e.gain || e.offset>=audioBytes || e.bytes>audioBytes-e.offset || e.bytes<8) continue;
            for(auto &v:music) if(!v.effect) {
                v={&e,0,0,e.length+480,0,0,0,0};
                rewindWave(v);
                ++started;
                break;
            }
        }
        int value=0;
        for(auto &v:music) if(v.effect) {
            const auto &e=*v.effect;
            const unsigned count=e.encoding==2 ? (e.bytes-4)*2+1 : e.bytes/2;
            unsigned pos=v.cursor/24000;
            // Music entries use index for the SWAV loop start, in decoded samples.
            if(pos>=count) {
                if(!e.index || e.index>=count) { v.effect=nullptr; continue; }
                pos=e.index+(pos-count)%(count-e.index);
                v.cursor=std::uint64_t(pos)*24000+v.cursor%24000;
                rewindWave(v);
            }
            const int fade=std::min({480u,8*(v.age+1),v.end-v.age});
            value+=decode(v,pos)*int(e.gain)*fade/(480*580);
            v.cursor+=e.hz;
            if(++v.age==v.end) v.effect=nullptr;
        }
        value=value*gain/127;
        mix[j]+=value;
        peak=std::max(peak,std::abs(value));
        ++sampleTime;
    }
    // A fade-in can start silently and a short cue can finish before the
    // next periodic report. Record its first audible block independently.
    if(peak && (!peakLogged || rendered%120==0)) {
        peakLogged=true;
        std::fprintf(stderr,"[bgm] f=%u id=%u sample=%u notes=%u peak=%d\n",
            rendered,song->id,sampleTime,started,peak);
    }
}
};
static MusicLayer background, fanfare;
