// Native EEPROM boundary. The original SaveData2 primary/mirror and checksum
// algorithm remains the caller; this file replaces only the ARM7 card device.
#include "types.h"
#include "nitro/card/card_common.h"
#include "nitro/os/spinLock.h"
#include "nitro/os/system.h"
extern "C" {
u32 sm64ds_native_backup_ready();
u32 sm64ds_native_backup_read(u32, u32, u32);
u32 sm64ds_native_backup_write(u32, u32, u32);
[[noreturn]] void sm64ds_platform_panic(u32);
}
namespace {
u64 allocated;
bool initialized;
int selectedType;
int owner = -3;
u32 references;
OSThreadQueue waiters;
int lastResult;
bool validLock(u16 id) {
    return id >= 0x40 && id < 0x70 && (allocated & (1ULL << (id - 0x40)));
}
void requireDevice() {
    if (!initialized || selectedType != 0xd01 || owner == -3 || !references)
        sm64ds_platform_panic(833);
}
int complete(int result, MIDmaCallback callback, void *argument, int asynchronous) {
    // File I/O completes on the cooperative game thread. An asynchronous
    // submission is accepted and already complete when its callback runs;
    // CARDi_WaitAsync still reports the actual device result, including errors.
    lastResult = result;
    if (callback) callback(argument);
    return asynchronous ? 1 : result;
}
}
extern "C" {
s32 OS_GetLockID() {
    const OSIntrMode mask = OS_DisableInterrupts();
    for (u32 index = 0; index < 48; ++index) {
        const u64 bit = 1ULL << index;
        if (!(allocated & bit)) {
            allocated |= bit; OS_RestoreInterrupts(mask); return 0x40 + index;
        }
    }
    OS_RestoreInterrupts(mask); return -3;
}
void OS_ReleaseLockID(u16 id) {
    const OSIntrMode mask = OS_DisableInterrupts();
    if (!validLock(id) || owner == id) sm64ds_platform_panic(830);
    allocated &= ~(1ULL << (id - 0x40));
    OS_RestoreInterrupts(mask);
}
void CARD_Init() {
    if (!sm64ds_native_backup_ready()) sm64ds_platform_panic(831);
    initialized = true;
}
void CARD_IdentifyBackup(int type) {
    if (!initialized || type != 0xd01) sm64ds_platform_panic(832);
    selectedType = type;
    lastResult = 1;
}
u32 CARD_GetBackupTotalSize() { return selectedType == 0xd01 ? 8192 : 0; }
int CARD_GetCurrentBackupType() { return selectedType; }
void CARD_LockBackup(u16 id) {
    const OSIntrMode mask = OS_DisableInterrupts();
    if (!validLock(id)) sm64ds_platform_panic(834);
    if (owner != id) {
        while (owner != -3) OS_SleepThread(&waiters);
        owner = id;
    }
    if (references == 0xffffffff) sm64ds_platform_panic(835);
    ++references;
    lastResult = 1;
    OS_RestoreInterrupts(mask);
}
void CARD_UnlockBackup(u16 id) {
    const OSIntrMode mask = OS_DisableInterrupts();
    if (owner != id || !references) sm64ds_platform_panic(836);
    if (!--references) {
        owner = -3;
        OS_WakeupThread(&waiters);
    }
    lastResult = 1;
    OS_RestoreInterrupts(mask);
}
int CARDi_WaitAsync() { return lastResult; }
int func_02060558(u32 offset, void *destination, u32 length,
                  MIDmaCallback callback, void *argument, int asynchronous) {
    requireDevice();
    return complete(sm64ds_native_backup_read(offset, (u32)destination, length), callback, argument, asynchronous);
}
int func_02060484(u32 offset, const void *source, u32 length,
                  MIDmaCallback callback, void *argument, int asynchronous) {
    requireDevice();
    return complete(sm64ds_native_backup_write(offset, (u32)source, length), callback, argument, asynchronous);
}
}
