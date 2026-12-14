// Native frame presentation. Game code submits geometry and register state;
// neither scene progression nor title pixels are synthesized by this layer.
#include "ntr/gx.h"
#include "ntr/ppu.h"
#include <cstdint>
#include <cstdio>
#include <ctime>
#include <cerrno>
#include <unistd.h>
#include <cstdlib>
#include <sys/mman.h>
#include <sys/stat.h>
#include <fcntl.h>
#include <sched.h>
extern "C" void sm64ds_title_snapshot(std::uint32_t);
#ifdef SM64DS_COURT
namespace ntr { void rgdds_panel(uint32_t *, bool); }

// gx::view_to_clip multiplies projected X by (4/3)*present_h/present_w.
// Expand only the render copy of the CPU clipper by the reciprocal, from the camera's original
// Q12 aspect each time. The camera projection and all depth limits stay intact.
extern "C" int rg_clip_aspect(int aspect) {
    const int num = 3 * ntr::present_w();
    const int den = 4 * ntr::present_h();
    if (num <= den || den <= 0 || aspect <= 0) return aspect;
    return int((std::int64_t(aspect) * num + den - 1) / den);
}
void sm64ds_mix_frame(std::int16_t *);
extern "C" {
std::uint32_t sm64ds_active_scene();
extern int data_0208ee44;
extern unsigned char gCurrentStarId, gCollectedStarId, gNewStarCollected;
extern signed char gNumRedCoins[4], gNumStageStars[4];
extern short gNumCoins[4];
extern std::uint32_t gPlayers[4], gRunningKuppaScript;
extern std::uint16_t gKuppaScriptFrame;
extern std::int8_t gCurrentSublevel;
extern unsigned data_0209caa0[], gCamera;
extern unsigned char data_0209d660, data_0209d6bc;
unsigned _ZN8dActor_c15FindWithActorIDEjPS_(unsigned,unsigned);
extern unsigned char data_0209f498[], gGamePaused, data_0209f20c, data_02086fcc[];
}
#include "rg_controls.h"
#endif
#ifdef SM64DS_FAST_DIAGNOSTIC
extern "C" std::int8_t gNextSublevel;
extern "C" std::int16_t sm64ds_field_data[];
// Only the unpackageable diagnostic binary can test alternate entrances.
// No change to the ROM, collected stars, AI or player state.
static void setupTestEntrance() {
    const char *test=std::getenv("RGDDS_TEST_STAGE");
    if(!test || gNextSublevel!=6) return;
    const int target=std::atoi(test);
    if(target==6) {
        auto at=sm64ds_field_data+(0x211e508-0x211e3c0)/2;
        if(at[1]!=-6225) return;
        at[1]=1501; at[2]=4600; at[3]=-4600; at[5]=0x8000;
    } else if(target==3 || target==7 || target==29 || target==50) gNextSublevel=target;
    else return;
    std::fprintf(stderr,"[test-entrance] stage=%d\n",target);
}
extern "C" int __real_func_02046590(std::uint32_t,std::uint32_t);
extern "C" int __wrap_func_02046590(std::uint32_t model,std::uint32_t name) {
    auto ptr=[](std::uint32_t a){return reinterpret_cast<const std::uint32_t *>(static_cast<std::uintptr_t>(a));};
    std::fprintf(stderr,"[material] model=%08x n=%u first=%.28s wanted=%08x %.28s from=%p\n",
        model,ptr(model)[9],(const char*)ptr(ptr(ptr(model)[10])[0]),name,(const char*)ptr(name),__builtin_return_address(0));
    return __real_func_02046590(model,name);
}
extern "C" std::uint32_t __real_LoadFile(int);
extern "C" std::uint32_t __wrap_LoadFile(int id) {
    auto out=__real_LoadFile(id);
    std::fprintf(stderr,"[asset] %04x -> %08x\n",id,out);
    return out;
}
#endif

namespace {
ntr::Framebuffer geometry;
std::uint32_t *video;
std::uint64_t begun;
ntr::SubFramebuffer mainPanel, subPanel;
std::uint32_t presented;
std::uint64_t deadline;
std::uint32_t titleState[16];
bool streaming;
bool stageNotice;
bool writeAll(const void *data, std::size_t bytes) {
    auto *p = static_cast<const unsigned char *>(data);
    while (bytes) {
        const auto n = write(STDOUT_FILENO, p, bytes);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return false;
        p += n; bytes -= n;
    }
    return true;
}
bool writeHeader(std::uint32_t frame) {
    const std::uint32_t words[] = {0x534d3635, ntr::SCREEN_W, ntr::SCREEN_H, frame};
    unsigned char bytes[16];
    for (unsigned i = 0; i < 4; ++i) for (unsigned j = 0; j < 4; ++j)
        bytes[i*4+j] = words[i] >> (24-j*8);
    return writeAll(bytes, sizeof(bytes));
}
std::uint64_t nanos() {
    timespec now{}; clock_gettime(CLOCK_MONOTONIC, &now);
    return static_cast<std::uint64_t>(now.tv_sec) * 1000000000ULL + now.tv_nsec;
}
}
bool sm64ds_valid_overlay(std::uint32_t);
extern "C" std::uint32_t sm64ds_strict_stage();
extern "C" std::uint32_t sm64ds_stage_preview(std::uint32_t level, std::uint32_t address, std::uint32_t count) {
    if (count > 12 || count < 2) return 0;
    const auto *ids = reinterpret_cast<const std::uint32_t *>(static_cast<std::uintptr_t>(address));
    std::fprintf(stderr, "[stage] level=%u overlays=", level);
    for (unsigned i = 0; i < count; ++i) {
        std::fprintf(stderr, "%s%u", i ? "," : "", ids[i]);
        if (!sm64ds_valid_overlay(ids[i])) {
            std::fprintf(stderr, " invalid\n");
            return 0;
        }
    }
    const bool strict = sm64ds_strict_stage();
    std::fprintf(stderr, " action=%s\n", strict ? "load" : "return-to-title");
    stageNotice = !strict;
    return !strict;
}
extern "C" bool sm64ds_native_stream_start() {
#ifdef SM64DS_COURT
    const char *path=std::getenv("RGDDS_VIDEO_FILE");
    const int fd=path ? open(path,O_RDWR|O_NOFOLLOW) : -1;
    constexpr size_t size=(ntr::SCREEN_W*ntr::SCREEN_H+320*192)*4;
    struct stat st{};
    if(fd<0 || fstat(fd,&st) || st.st_size!=size) return false;
    void *p=mmap(nullptr,size,PROT_WRITE|PROT_READ,MAP_SHARED,fd,0);
    close(fd);
    if(p==MAP_FAILED) return false;
    video=static_cast<std::uint32_t *>(p);
#endif
    streaming = true;
    return writeHeader(0);
}
extern "C" std::uint32_t sm64ds_native_read_input(std::uint32_t address) {
    unsigned char bytes[16]; unsigned at = 0;
    while (at < sizeof(bytes)) {
        const auto n = read(STDIN_FILENO, bytes + at, sizeof(bytes) - at);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return 0;
        at += n;
    }
    auto *out = reinterpret_cast<std::uint32_t *>(static_cast<std::uintptr_t>(address));
    for (unsigned i = 0; i < 4; ++i) out[i] = (static_cast<std::uint32_t>(bytes[i*4]) << 24)
        | (bytes[i*4+1] << 16) | (bytes[i*4+2] << 8) | bytes[i*4+3];
#ifdef SM64DS_COURT
    if (!rg::pad.decode(out)) return 0;
    // Digital navigation outside of the in-game analog movement path.
    if (!rg::pad.mode || !rg::allowed()) {
        const auto &stick=rg::pad.left;
        if (stick.x>1800) out[0]|=0x10;
        if (stick.x< -1800) out[0]|=0x20;
        if (stick.y< -1800) out[0]|=0x40;
        if (stick.y>1800) out[0]|=0x80;
    }
#endif
    if (out[0] > 0xfff || out[1] > 1 || out[2] > 255 || out[3] > 255) return 0;
    static std::uint32_t previousKeys, previousTouch;
    if (out[0] != previousKeys || out[1] != previousTouch) {
        std::fprintf(stderr, "[input] keys=%03x touch=%u x=%u y=%u\n", out[0], out[1], out[2], out[3]);
        previousKeys = out[0]; previousTouch = out[1];
    }
    return 1;
}
#ifdef NTR_RGDDS
// Restrict only the native worker and its subsequently created raster pool.
// Keep the system mask if this isn't the DDS 3+4+1 layout or sysfs is hidden.
static void preferPerformanceCores() {
    cpu_set_t allowed,fast;
    if (sched_getaffinity(0,sizeof allowed,&allowed) || CPU_COUNT(&allowed)!=8) return;
    CPU_ZERO(&fast);
    for (int i=0;i<8;++i) {
        if (!CPU_ISSET(i,&allowed)) return;
        char path[96];
        std::snprintf(path,sizeof path,"/sys/devices/system/cpu/cpu%d/cpu_capacity",i);
        auto *file=std::fopen(path,"r");
        if (!file) return;
        int capacity=0;
        int readCount=std::fscanf(file,"%d",&capacity);
        std::fclose(file);
        if (readCount!=1 || capacity<=0) return;
        if (capacity>=768) CPU_SET(i,&fast);
    }
    if (CPU_COUNT(&fast)==5 && !sched_setaffinity(0,sizeof fast,&fast))
        std::fprintf(stderr,"[render] using five performance cores\n");
}
#endif

extern "C" void sm64ds_native_frame_begin(std::uint32_t frame) {
#ifdef NTR_RGDDS
    static const bool configured=(preferPerformanceCores(),true);
    (void)configured;
#endif
    alarm(8);
    begun=nanos();
    if (!deadline) deadline = begun;
    if (frame < 3 || frame % 30 == 0) std::fprintf(stderr, "[frame] %u begin\n", frame);
#ifdef SM64DS_COURT
    const bool onTop=(*reinterpret_cast<volatile std::uint16_t *>(0x04000304)&0x8000)!=0;
    const bool stage=sm64ds_active_scene()==3;
    const int scale=stage ? ntr::RG_SCALE : 3;
    ntr::active_w=320*scale;
    ntr::active_h=192*scale;
    ntr::set_present_native(!onTop || !stage);
#endif
    ntr::gx_reset();
}
extern "C" void sm64ds_native_frame_present(std::uint32_t frame) {
    unsigned periods=1;
#ifdef SM64DS_COURT
    // The scene selects its own VBlanks per step. Keep one input packet and
    // one frame per step. Music and PCM still advance at 48,000 stereo frames/s.
    periods=data_0208ee44==2 ? 2 : 1;
    std::int16_t pcm[3200];
    sm64ds_mix_frame(pcm);
    if (periods==2) sm64ds_mix_frame(pcm+1600);
    const auto scene=sm64ds_active_scene();
    static unsigned lastScene=~0u,lastFlags=~0u;
    const unsigned flags=(unsigned char)gCurrentSublevel | (gCurrentStarId<<8)
        | (gCollectedStarId<<16) | (unsigned(gNewStarCollected)<<24);
    const bool mapChanged = scene!=lastScene || ((flags^lastFlags)&0xff)!=0;
    if (scene!=lastScene || flags!=lastFlags || frame%150==0) {
        std::fprintf(stderr,"[progress] f=%u scene=%u level=%d mission=%u collected=%u new=%u coins=%d red=%d silver=%d\n",
            frame,scene,gCurrentSublevel,gCurrentStarId,gCollectedStarId,gNewStarCollected,
            gNumCoins[0],gNumRedCoins[0],gNumStageStars[0]);
        lastScene=scene; lastFlags=flags;
    }
    if (frame%15==0 && gPlayers[0] >= 0x30000000 && gPlayers[0] < 0x30fff000) {
        const auto *p = reinterpret_cast<const unsigned char *>(static_cast<std::uintptr_t>(gPlayers[0]));
        const auto *pos = reinterpret_cast<const std::int32_t *>(p+0x5c);
        std::fprintf(stderr,"[player] f=%u level=%d char=%u xyz=%d,%d,%d script=%08x tick=%u noControl=%u air=%u entry=%u state=%08x\n",
                     frame,gCurrentSublevel,p[0x6d9],pos[0],pos[1],pos[2],gRunningKuppaScript,
                     gKuppaScriptFrame,p[0x709],p[0x6de],p[0x711],*reinterpret_cast<const unsigned *>(p+0x370));
        if (rg::pad.mode && gCamera>=0x30000000 && gCamera<0x30fff000) {
            const auto *cam=reinterpret_cast<const short*>(uintptr_t(gCamera));
            const auto *fields=reinterpret_cast<const unsigned*>(uintptr_t(gCamera));
            const unsigned first=unsigned(uintptr_t(data_02086fcc));
            const auto *ctl=reinterpret_cast<const short*>(data_0209f498);
            std::fprintf(stderr,"[sticks] f=%u mode=%d L=%d,%d R=%d,%d mag=%d angle=%d orbit=%d yaw=%d pitch=%d tilt=%d area=%d base=%d flags=%x allowed=%u zoom=%u\n",
                         frame,rg::pad.mode,rg::pad.left.x,rg::pad.left.y,rg::pad.right.x,rg::pad.right.y,
                         ctl[4],ctl[7],rg::orbit.last==rg::pad.tick,cam[0x17c/2],cam[0x17e/2],rg::orbit.tilt,
                         int(fields[0x140/4]-first)/40,int(fields[0x13c/4]-first)/40,fields[0x154/4],unsigned(rg::allowed()),p[0x715]);
        }
        if (!gRunningKuppaScript) {
            auto ptr=[](unsigned a){return reinterpret_cast<const unsigned char *>(static_cast<uintptr_t>(a));};
            auto r=_ZN8dActor_c15FindWithActorIDEjPS_(187,0);
#ifdef SM64DS_FAST_DIAGNOSTIC
            if(gCurrentSublevel==6) {
                if(pos[1]>4000*4096) {
                    for(unsigned b=0,limit=0;limit<48;++limit) {
                        b=_ZN8dActor_c15FindWithActorIDEjPS_(206,b);
                        if(!b) break;
                        const auto *bomb=reinterpret_cast<const int*>(ptr(b)+0x5c);
                        if(bomb[1]>3900*4096)
                            std::fprintf(stderr,"[throw] %u bomb=%d,%d,%d yaw=%d\n",frame,bomb[0]/4096,
                                bomb[1]/4096,bomb[2]/4096,*reinterpret_cast<const short*>(p+0x8e));
                    }
                }
                auto boss=_ZN8dActor_c15FindWithActorIDEjPS_(189,0);
                if(boss) {
                    auto read=[&](int offset){return *reinterpret_cast<const int*>(ptr(boss)+offset);};
                    std::fprintf(stderr,"[king] %u xyz=%d,%d,%d hp=%d state=%x step=%d intro=%d\n",
                        frame,read(0x5c)/4096,read(0x60)/4096,read(0x64)/4096,read(0x500),
                        read(0x420),ptr(boss)[0x499],ptr(boss)[0x508]);
                }
            }
#endif
            auto k=_ZN8dActor_c15FindWithActorIDEjPS_(229,0);
            auto v=r?reinterpret_cast<const int*>(ptr(r)+0x5c):nullptr;
            std::fprintf(stderr,"[quest] %u p=%d,%d,%d cam=%d flags=%x,%x talk=%u,%u rabbit=%d,%d,%d off=%d step=%d rs=%x key=%x\n",
                frame,pos[0]/4096,pos[1]/4096,pos[2]/4096,gCamera?*reinterpret_cast<const short*>(ptr(gCamera)+0x17c):0,
                data_0209caa0[1],data_0209caa0[2],data_0209d660,data_0209d6bc,v?v[0]/4096:0,v?v[1]/4096:0,v?v[2]/4096:0,
                r?ptr(r)[0x428]:-1,r?ptr(r)[0x41c]:-1,r?*reinterpret_cast<const unsigned*>(ptr(r)+0x364):0,k);
        }
    }
#endif
#ifdef SM64DS_FAST_DIAGNOSTIC
    extern unsigned diagnosticFrames;
    if(!streaming) setupTestEntrance();
    if (!streaming && frame + 4 < diagnosticFrames) { ++presented; alarm(0); return; }
#endif
    ntr::ppu_vram_publish();
    const auto drawStart=nanos();
    ntr::gx_clear_fill(geometry);
    ntr::gx_render(geometry);
#ifdef NTR_RGDDS
    // Star selection keeps the DS projection and HUD. Extend its opaque
    // rear plane across the unused columns before 2D composition and fades.
    if (scene==4 && ntr::present_w()<ntr::active_w &&
        ((*reinterpret_cast<volatile std::uint32_t*>(0x04000350) >> 16) & 31)==31) {
        const int left=ntr::present_x(), right=left+ntr::present_w();
        const auto clear=ntr::gx_clear_argb();
        for (int y=0; y<ntr::active_h; ++y) {
            auto row=geometry.px[y];
            std::fill(row,row+left,clear);
            std::fill(row+right,row+ntr::active_w,clear);
        }
    }
#endif
    const auto drawEnd=nanos();
    const bool mainOnTop = (*reinterpret_cast<volatile std::uint16_t *>(0x04000304) & 0x8000) != 0;
#ifdef SM64DS_COURT
    ntr::rgdds_panel(video,mainOnTop);
#endif
    ntr::ppu_scanout_main(mainPanel, &geometry, ntr::gx_coverage());
    ntr::ppu_display_capture(&mainPanel.px[0][0], 256, 192);
    ntr::ppu_scanout_sub(subPanel);
#ifdef SM64DS_COURT
    // Check the actual lower-panel buffer only when switching maps under a
    // full-screen fade. No per-frame scan or capture during normal play.
    if (mapChanged && mainOnTop && video && streaming) {
        const auto control=*reinterpret_cast<volatile std::uint16_t*>(0x04001050);
        const auto level=*reinterpret_cast<volatile std::uint16_t*>(0x04001054);
        if ((control==0xff || control==0xbf) && (level&31)>=16) {
            const unsigned target=control==0xff ? 0 : 0xffffff;
            const auto *lower=video+ntr::SCREEN_W*ntr::SCREEN_H;
            unsigned different=0;
            for (int i=0;i<256*192;++i) different+=(lower[i]&0xffffff)!=target;
            std::fprintf(stderr,"[map-fade] f=%u scene=%u level=%d target=%06x different=%u\n",
                         frame,scene,gCurrentSublevel,target,different);
        }
    }
    ntr::rgdds_panel(nullptr,false);
#endif
    ++presented;
    if (frame < 3 || frame % 30 == 0) {
        std::fprintf(stderr, "[frame] %u presented A=%08x B=%08x power=%04x\n", frame,
            *reinterpret_cast<volatile std::uint32_t *>(0x04000000),
            *reinterpret_cast<volatile std::uint32_t *>(0x04001000),
            *reinterpret_cast<volatile std::uint16_t *>(0x04000304));
        std::uint32_t counts[256], ports, fifo, swap, resets;
        ntr::gx_debug_commands(counts, ports, fifo, swap, resets, true);
        sm64ds_title_snapshot(reinterpret_cast<std::uintptr_t>(titleState));
        unsigned covered = 0;
        const auto coverage = ntr::gx_coverage();
        if (coverage) for (int y=0; y<ntr::active_h; ++y)
            for (int x=0; x<ntr::active_w; ++x) covered+=coverage[y*ntr::SCREEN_W+x]!=0;
        std::fprintf(stderr, "[title] workframe=%u ready=%u growth=%u states=%d/%d/%d ticks=%u/%u/%u visible=%u scale=%u language=%u fifo=%u begin=%u vertices=%u covered=%u blend=%04x/%04x bright=%04x/%04x\n",
            titleState[0], titleState[1], titleState[2], titleState[3], titleState[5], titleState[7], titleState[4], titleState[6], titleState[8], titleState[9], titleState[10], titleState[11], fifo, counts[0x40], counts[0x23], covered,
            *reinterpret_cast<volatile std::uint16_t *>(0x04000050), *reinterpret_cast<volatile std::uint16_t *>(0x04001050),
            *reinterpret_cast<volatile std::uint16_t *>(0x0400006c), *reinterpret_cast<volatile std::uint16_t *>(0x0400106c));
        std::fprintf(stderr, "[figure] visible=%u frame=%u/%u speed=%u\n", titleState[12], titleState[13], titleState[14], titleState[15]);
    }
    // The app schedules input requests on display vsync. A second clock
    // here would accumulate phase drift and alternate short and long frames.
    if (!video) {
        deadline += 16666667ULL*periods;
        const auto now = nanos();
        if (deadline > now
#ifdef SM64DS_FAST_DIAGNOSTIC
            && streaming
#endif
        ) {
            const auto wait = deadline - now;
            timespec duration{static_cast<time_t>(wait / 1000000000), static_cast<long>(wait % 1000000000)};
            while (nanosleep(&duration, &duration) && errno == EINTR) {}
        } else if (now - deadline > 100000000) deadline = now;
    }
    alarm(0);
    if (streaming) {
#ifdef SM64DS_COURT
        static unsigned long long cpu,gx,ppu,slow;
        const auto finish=nanos();
        const auto us=(finish-begun)/1000;
        cpu+=us; gx+=(drawEnd-drawStart)/1000; ppu+=(finish-drawEnd)/1000;
        if(us>slow) slow=us;
        if(frame%60==59) {
            std::fprintf(stderr,"[cost] f=%u total_us=%llu gx=%llu ppu=%llu max=%llu\n",frame,cpu/60,gx/60,ppu/60,slow);
            cpu=gx=ppu=slow=0;
        }
        if(frame%60==0)
            std::fprintf(stderr,"[pace] f=%u ms=%llu hz=%u view=%dx%d engine=%c\n",
                frame,(unsigned long long)(nanos()/1000000),60/periods,ntr::present_w(),ntr::active_h,mainOnTop?'A':'B');
#else
        const auto &top = mainOnTop ? mainPanel : subPanel;
#endif
        const auto &bottom = mainOnTop ? subPanel : mainPanel;
        const auto sequence = ((frame + 1) & 0x0fffffffu) | ((periods-1)<<30) | (stageNotice ? 0x80000000u : 0u);
        stageNotice = false;
#ifdef SM64DS_COURT
        if (!writeHeader(sequence | (mainOnTop ? 0u : 0x20000000u) | (ntr::active_h==576 ? 0x10000000u : 0u))) std::_Exit(0);
#else
        if (!writeHeader(sequence) || !writeAll(top.px, sizeof(top.px))
            || !writeAll(bottom.px, sizeof(bottom.px))) std::_Exit(0);
#endif
#ifdef SM64DS_COURT
        if (!writeAll(pcm,3200*periods)) std::_Exit(0);
#endif
    }
}
bool sm64ds_native_save_frames() {
    if (!presented) sm64ds_native_frame_present(0);
    const bool mainOnTop = (*reinterpret_cast<volatile std::uint16_t *>(0x04000304) & 0x8000) != 0;
    const bool saved = ntr::ppu_write_bmp_sub("/data/local/tmp/sm64ds-native-top.bmp", mainOnTop ? mainPanel : subPanel)
        && ntr::ppu_write_bmp_sub("/data/local/tmp/sm64ds-native-bottom.bmp", mainOnTop ? subPanel : mainPanel);
    ntr::ppu_write_bmp("/data/local/tmp/sm64ds-native-geometry.bmp", geometry);
    for (unsigned engine = 0; engine < 2; ++engine) {
        auto *control = reinterpret_cast<volatile std::uint32_t *>(0x04000000 + engine * 0x1000);
        const auto original = *control;
        for (unsigned layer = 0; layer < 5; ++layer) {
            if (!(original & (0x100u << layer))) continue;
            *control = (original & ~0x1f00u) | (0x100u << layer);
            ntr::SubFramebuffer probe{};
            if (engine == 0) ntr::ppu_scanout_main(probe, &geometry, ntr::gx_coverage());
            else ntr::ppu_scanout_sub(probe);
            char path[128]; std::snprintf(path, sizeof(path), "/data/local/tmp/sm64ds-layer-%u-%u.bmp", engine, layer);
            ntr::ppu_write_bmp_sub(path, probe);
        }
        *control = original;
    }
    return saved;
}

extern "C" void rg_pile_recovery(int x,int y,int z,int floor) {
    std::fprintf(stderr,"[pile-recovery] xyz=%d,%d,%d floor=%d\n",x,y,z,floor);
}
