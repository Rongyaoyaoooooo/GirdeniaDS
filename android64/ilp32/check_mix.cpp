// On-device QA. Only timing and levels leave the mixer, never the PCM.
#include "native_audio.cpp"
int gSubSoundID=-1, gMusicVolume=127<<12, gSubVolume=127<<12;
extern "C" {
std::uint32_t gRunningKuppaScript;
std::int8_t gCurrentSublevel;
unsigned data_02099fa8=90, data_02099fac=550;
unsigned scene=3;
unsigned sm64ds_active_scene() { return scene; }
int current=-1;
int sm64ds_current_score() {return current;}
}
static bool measure(int arc,int id,int ticks) {
    sd_mix_reset();
    sd_seq_reset();
    current=arc<0 ? id : -1;
    int p=arc<0 ? 0 : playEffect(arc,id,32);
    if(p<0) return false;
    int peak=0,first=-1,last=-1,active=0,clipped=0;
    unsigned hash=2166136261u;
    for(int t=0;t<ticks;t++) {
        short pcm[1600];
        sm64ds_mix_frame(pcm);
        int value=0;
        for(short x:pcm) {
            value=std::max(value,std::abs(int(x)));
            clipped+=std::abs(int(x))>=32767;
            hash=(hash^unsigned(x))*16777619u;
        }
        peak=std::max(peak,value);
        if(value>16) {
            if(first<0) first=t;
            last=t;
            active++;
        }
    }
    std::printf("mix arc=%d id=%d notes=%u peak=%d first=%d last=%d active=%d clipped=%d hash=%08x running=%d\n",
        arc,id,slots[p].notes,peak,first,last,active,clipped,hash,sd_seq_active(p));
    return active>0 && peak>128 && slots[p].notes>0;
}
static bool slip(bool change) {
    sd_mix_reset();
    sd_seq_reset();
    current=-1;
    scene=3;
    gCurrentSublevel=2;
    unsigned token=0;
    int last=-1,peak=0,stopped=-1;
    for(int t=0;t<120;t++) {
        if(t<20 && !(t&1))
            token=__wrap_func_0201226c(token,0,227,0,32<<12,0);
        if(!token) return false;
        if(t==20 && change) gCurrentSublevel=6;
        short out[1600];
        sm64ds_mix_frame(out);
        if(!sd_seq_active(token&15) && stopped<0) stopped=t;
        for(short sample:out) {
            if(std::abs(int(sample))>16) last=t;
            peak=std::max(peak,std::abs(int(sample)));
        }
    }
    std::printf("slip change=%d peak=%d stopped=%d last=%d\n",int(change),peak,stopped,last);
    return peak>128 && stopped==(change ? 20 : 21) && last>=18 && last<40;
}
// Two lifts share one sequence. Reversing actor order must not move
// the perceived source. Compare actual stereo output, not just slot ids.
static unsigned lifts(int order) {
    sd_mix_reset();
    sd_seq_reset();
    current=-1; scene=3; gCurrentSublevel=6;
    unsigned a=0,b=0,hash=2166136261u,peak=0;
    for(int tick=0;tick<90;tick++) {
        if(!(tick&1)) {
            if(order==1) b=holdSound(b,3,141,33,350,0,0);
            a=holdSound(a,3,141,33,-60,0,0);
            if(order==2) b=holdSound(b,3,141,33,350,0,0);
            if(!a || (order && b!=a)) return 0;
        }
        short out[1600];
        sm64ds_mix_frame(out);
        for(short x:out) {
            hash=(hash^unsigned(x))*16777619u;
            peak=std::max(peak,unsigned(std::abs(int(x))));
        }
    }
    std::printf("lifts order=%d hash=%08x peak=%u\n",order,hash,peak);
    return peak ? hash : 0;
}
static bool changeLevel() {
    sd_mix_reset();sd_seq_reset();current=-1;scene=3;gCurrentSublevel=6;
    short out[1600];
    unsigned old=holdSound(0,3,141,33,0,0,0);
    sm64ds_mix_frame(out);
    gCurrentSublevel=7;
    unsigned next=holdSound(0,3,141,33,0,0,0);
    sm64ds_mix_frame(out);
    bool live=sd_seq_active(next&15);
    std::printf("swap old=%u next=%u live=%d\n",old,next,int(live));
    return old && next && old!=next && live;
}
int main(int argc,char **argv) {
    if(argc!=2 || !sm64ds_native_audio_open(argv[1])) return 1;
    bool ok=true;
    for(int i:{6,7,23,105}) ok&=measure(2,i,180);
    ok&=measure(3,327,180);
    for(int i:{192,193,196,216}) ok&=measure(1,i,120);
    ok&=measure(1,261,720);
    for(int i:{70,71,75}) ok&=measure(-1,i,2100);
    ok&=slip(false);
    ok&=slip(true);
    unsigned single=lifts(0),farFirst=lifts(1),nearFirst=lifts(2);
    ok&=single && single==farFirst && single==nearFirst;
    ok&=changeLevel();
    return ok ? 0 : 2;
}
