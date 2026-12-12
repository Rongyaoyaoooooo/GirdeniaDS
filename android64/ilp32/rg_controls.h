// Controller values are transported in unused bits of the existing 16-byte
// frame. Original replay packets (mode 0) keep the exact DS path.
#pragma once
#include <algorithm>
#include <cmath>

void rg_turn_sound();
namespace rg {
struct Axis {
    int x, y, length;
    void read(int a,int b) {
        const int radius=int(std::sqrt(float(a*a+b*b)));
        // Circular dead zone, linear travel, no extra speed on diagonals.
        constexpr int dead=656;
        if (radius<=dead) { x=y=length=0; return; }
        length=std::min(4096,(radius-dead)*4096/(4096-dead));
        x=a*length/radius;
        y=b*length/radius;
    }
};
static bool allowed();
struct Input {
    int mode;
    bool center, latched, physical;
    int zoom, side;
    Axis left, right;
    unsigned tick;
    bool decode(uint32_t *w) {
        int raw[4];
        for (int i=0;i<4;i++) {
            raw[i]=int16_t(w[i]>>16);
            if (raw[i]<-4096 || raw[i]>4096) return false;
            w[i]&=0xffff;
        }
        mode=(w[0]>>12)&3;
        center=(w[0]&0x4000)!=0;
        physical=(w[0]&0x8000)!=0;
        w[0]&=0xfff;
        left.read(raw[0],raw[1]);
        right.read(raw[2],raw[3]);
        // A single latch spans both axes and all camera states. One flick
        // cannot zoom and turn, or retrigger while a view changes.
        zoom=side=0;
        if (right.length<1100) latched=false;
        if (!latched && right.length>2200) {
            latched=true;
            if (mode==1 && !center && allowed()) {
                if (std::abs(right.y)>std::abs(right.x)) zoom=right.y<0 ? -1 : 1;
                else side=right.x>0 ? 1 : -1;
            }
        }
        ++tick;
        return true;
    }
};

// Small off-axis components are common during a hard horizontal sweep.
// Suppress them near a cardinal axis, then blend into full diagonal control.
static int cardinal(int value,int other) {
    int cross=std::abs(other);
    int span=4*std::abs(value)-cross;
    if (span<=0) return 0;
    if (span>=2*cross) return value;
    return value*span/(2*cross);
}

struct Orbit {
    int stage,mode,vel,tilt,hold,turn;
    bool manualPitch;
    unsigned last;
    int recent;
    bool begin(const Input &pad,int level,bool allow) {
        if (!allow || !pad.mode || pad.mode==3) { *this={}; return false; }
        if (last+1!=pad.tick || mode!=pad.mode || stage!=level) {
            *this={};
            mode=pad.mode;
            stage=level;
        }
        last=pad.tick;
        int x=pad.right.x, y=pad.right.y;
        if (pad.center) {
            recent=40;
            hold=vel=turn=tilt=0;
            manualPitch=false;
        } else if (x || y) recent=0;
        if (mode==1) {
            // US Lakitu side buttons: 16 steps of 0x200, one turn per edge.
            if (pad.side) turn=16*pad.side;
        } else {
            // Input is already radially dead-zoned. Use the current sample,
            // including an immediate stop on release or direction reversal.
            vel=-cardinal(x,y)*1060/4096;
            if (x||y) hold=60;
            else if (hold) --hold;
        }
        return true;
    }
    int yaw(const Input &pad,int polar,int previous,int behind,int movement,bool close) {
        // Free orbit uses the last resolved camera heading. Using the bearing
        // to the previous eye here would turn a sideways run into a circle.
        if (mode==2) polar=previous;
        const int d=int16_t(behind-polar);
        if (recent) {
            --recent;
            if (std::abs(d)<160) recent=0;
            return int16_t(polar+std::clamp(d/4,-1800,1800));
        }
        if (mode==1) {
            if (turn) {
                if (std::abs(turn)==16) rg_turn_sound();
                int sign=turn>0 ? 1 : -1;
                turn-=sign;
                return int16_t(polar+sign*0x200);
            }
            // The default US camera moves with the player-to-camera bearing.
            // Facing correction at rest, faster when forced very close.
            int speed=close ? 0x1000 : movement>4096 ? 0 : pad.left.length ? 0x20 :
                      (stage==2 ? 0x100 : 0xc0);
            return int16_t(polar+std::clamp(d,-speed,speed));
        }
        if (hold || vel) return int16_t(polar+vel);
        // Let strafing and backpedalling keep their direction. Assist only
        // forward travel, without pulling around to face the player at rest.
        if (movement<4096 || pad.left.y>=-900 || std::abs(pad.left.x)>640 || std::abs(d)>0x4400) return polar;
        int limit=(-pad.left.y-900)*310/3196;
        return int16_t(polar+std::clamp(d/24,-limit,limit));
    }
};
static Input pad{};
static Orbit orbit{};
static bool allowed() {
    auto p=gPlayers[0];
    return sm64ds_active_scene()==3 && !gGamePaused && !data_0209f20c && !data_0209d660 &&
           !gRunningKuppaScript && p>=0x30000000 && p<0x30fff000 &&
           !*reinterpret_cast<const unsigned char*>(uintptr_t(p)+0x709);
}
}

// Called only by the stage's player input path. Menu and dialogue code
// still see the unmodified pad. DS pressed is a rising edge, not an OS repeat.
extern "C" int rg_gameplay_keys(unsigned pressed) {
    auto &p=rg::pad;
    if (!p.physical || !p.mode || !rg::allowed()) return 0;
    const unsigned vertical=pressed & 0xc0;
    if (vertical && !p.center) {
        p.zoom=vertical==0x40 ? -1 : vertical==0x80 ? 1 : 0;
        p.side=0;
    }
    return 1;
}
extern "C" int rg_zoom_step() { return rg::pad.zoom; }
static unsigned analogTick=~0u;
extern "C" void rg_used_stick() { analogTick=rg::pad.tick; }
extern "C" int rg_hide_circle() { return analogTick==rg::pad.tick; }
extern "C" int rg_axis(int i) {
    auto &p=rg::pad;
    if (i==0) return p.mode && rg::allowed();
    return i==1 ? p.left.x : i==2 ? p.left.y : p.left.length;
}
extern "C" int rg_manual_view(int level) {
    const auto &p=rg::pad;
    const auto &o=rg::orbit;
    return p.mode==2 && rg::allowed() &&
           (p.right.length || p.center || (o.mode==2 && o.stage==level && o.last+1==p.tick));
}
extern "C" int rg_camera_step(int level,int allow) {
    return rg::orbit.begin(rg::pad,level,allow && rg::allowed());
}
extern "C" int rg_camera_yaw(int polar,int previous,int behind,int movement,int close) {
    return rg::orbit.yaw(rg::pad,polar,previous,behind,movement,close);
}
// Heading and pitch use 65536 units per revolution. Start from the
// collision-resolved pitch, so reversing at a floor never needs a wind-up.
extern "C" int rg_camera_pitch(int pitch) {
    auto &o=rg::orbit;
    const auto &p=rg::pad;
    if (o.mode!=2 || p.center) return 65536;
    int y=rg::cardinal(p.right.y,p.right.x);
    const int delta=y*640/4096;
    if (delta) {
        o.tilt=std::clamp(pitch-delta,-9600,4096);
        o.manualPitch=true;
    }
    return o.manualPitch ? o.tilt : 65536;
}

