// The courtyard modules live in the static image for this process. Scene
// cleanup releases their file references and removes the actor registrations.
#include "nitro/os/system.h"
#include "nitro/os/spinLock.h"
#include "nitro/hw/registers.h"
#include "SpawnInfo.h"
extern "C" {
struct Registration { u32 module, id; BaseSpawnInfo<void> *profile; };
extern Registration court_registry[];
extern const u32 court_registration_count;
extern BaseSpawnInfo<void> **data_020a4bb8;
typedef void (*Initializer)();
struct Module { u32 id; Initializer *start, *stop; u32 count; };
extern Module court_modules[];
extern const u32 court_module_count;
extern void OS_SpinWait(u32);
u32 sm64ds_pump_alarms();
extern void sm64ds_overlay_event(u32,u32,u32);
extern u16 data_020755e0[],data_020755f0[],court_020755e0[],court_020755f0[];
static bool ran[103];
extern unsigned char data_ov080_0212869c[];
u32 sm64ds_court_has(u32 id) {
    for (u32 i=0;i<court_module_count;++i) if (court_modules[i].id == id) return 1;
    return 0;
}
u32 sm64ds_court_activate(u32 id) {
    if (id >= 103) return 7;
    for (auto p = court_modules; p < court_modules+court_module_count; ++p) {
        if (p->id != id) continue;
        if (p->stop - p->start != p->count) return 8;
        for (auto r = court_registry; r < court_registry+court_registration_count; ++r) {
            if (r->module != id) continue;
            if (r->id >= 0x187 || !r->profile || !r->profile->classInit ||
                r->profile->behaviorPriority != r->id || data_020a4bb8[r->id]) return 9;
        }
        if (id == 2) {
            __builtin_memcpy(data_020755e0,court_020755e0,16);
            __builtin_memcpy(data_020755f0,court_020755f0,16);
        }
        // The original overlay BSS was fresh on every castle entry. Its
        // painting VRAM slots have since been reused by the course.
        if (id == 80)
            for (unsigned i=0; i<19; ++i) data_ov080_0212869c[24*i]=0;
        if (!ran[id]) {
            for (auto f = p->start; f < p->stop; ++f) (*f)();
            ran[id] = true;
        }
        for (auto r = court_registry; r < court_registry+court_registration_count; ++r)
            if (r->module == id) data_020a4bb8[r->id] = r->profile;
        return 0;
    }
    return 1;
}
u32 sm64ds_court_release(u32 id) {
    for (auto r = court_registry; r < court_registry+court_registration_count; ++r)
        if (r->module == id) data_020a4bb8[r->id] = nullptr;
    return 0;
}
static OSLockWord cart;
s32 OS_TryLockCartridge(u16 id) {
    const auto old=OS_DisableInterrupts();
    const u32 held=cart.lockFlag;
    if (!held) { cart.lockFlag=id; cart.ownerID=id; REG_EXMEMCNT &= ~0x80; }
    OS_RestoreInterrupts(old);
    return held;
}
s32 OS_UnLockCartridge(u16 id) {
    const auto old=OS_DisableInterrupts();
    const bool held=cart.ownerID == id && id;
    if (held) { cart.ownerID=0; REG_EXMEMCNT |= 0x80; cart.lockFlag=0; }
    OS_RestoreInterrupts(old);
    return held ? 0 : -2;
}
u16 OS_ReadOwnerOfLockWord(OSLockWord *p) {
    return p == (OSLockWord *)HW_CTRDG_LOCK_BUF ? cart.ownerID : p->ownerID;
}
void SVC_WaitByLoop(int n) { if (n>0) OS_SpinWait((u32)n*4); }
void OS_Halt() { OS_SpinWait(67028); sm64ds_pump_alarms(); }
int func_01ffa344(u32 bits,int) {
    float value;
    __builtin_memcpy(&value,&bits,sizeof(value));
    if (value>=2147483648.0f) return 0x7fffffff;
    if (value<=-2147483648.0f) return (int)0x80000000;
    return value==value ? (int)value : 0;
}
}
#define SM64DS_COURTYARD
#include "game_overlays.cpp"
