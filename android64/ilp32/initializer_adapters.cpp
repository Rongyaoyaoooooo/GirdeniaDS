// These source-local types have external destructor names only because the
// matching build aliases them to existing cartridge routines. Supply their
// actual native C++ bodies, retaining the original object layouts.
#include "LevelRng.h"
#include "private/watchdog_alarm.h"
#include "SharedFilePtr.h"

struct VecOff { int x, y, z; ~VecOff(); };
struct Short2 { short x, y; ~Short2(); };
struct ZeroVector3s { short x, y, z; ~ZeroVector3s(); };
struct ZeroVector2 { int x, y; ZeroVector2() : x(0), y(0) {} ~ZeroVector2(); };
ZeroVector2::~ZeroVector2() {} // Vec2_Len.json: NullDestructor_0203d47c.
VecOff::~VecOff() {}       // Original alias: empty Vector3 destructor.
Short2::~Short2() {}       // Original alias: NoOpDestructor.
ZeroVector3s::~ZeroVector3s() {} // Original alias: NoOpDestructor.
LevelRng::~LevelRng() {}   // Original func_0201973c is empty.
WatchdogAlarm::~WatchdogAlarm() { func_0201aaec(this); }

extern void *func_02017acc(void *, unsigned);
extern int func_02017ab4(int);
struct DoorModelFilePtr : SharedFilePtr {
    DoorModelFilePtr(unsigned); ~DoorModelFilePtr();
};
struct DoorAnimationFileHandle : SharedFilePtr {
    DoorAnimationFileHandle(unsigned); ~DoorAnimationFileHandle();
};
DoorModelFilePtr::DoorModelFilePtr(unsigned id) { func_02017acc(this, id); }
DoorModelFilePtr::~DoorModelFilePtr() { func_02017ab4((int)this); }
DoorAnimationFileHandle::DoorAnimationFileHandle(unsigned id) { Construct(id); }
DoorAnimationFileHandle::~DoorAnimationFileHandle() { SharedFilePtr_Destruct_Anim((int)this); }
