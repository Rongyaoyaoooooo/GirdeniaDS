#include "types.h"
#include "SaveData.h"
#include "nitro/card/card_common.h"
#include "nitro/os/spinLock.h"
#include "nitro/os/thread.h"
#include "backup_probe_result.h"
extern "C" {
u32 CARD_GetBackupTotalSize();
int func_02060558(u32, void *, u32, MIDmaCallback, void *, int);
int func_02060484(u32, const void *, u32, MIDmaCallback, void *, int);
OSThreadInfo OSi_ThreadInfo;
OSThread **OSi_CurrentThreadPtr = &OSi_ThreadInfo.current;
OSSwitchThreadCallback OSi_SystemCallbackInSwitchThread;
u8 data_020a4b40[8];
u8 data_020a0f04;
// No scene process is active during this isolated save/SDK-thread component.
u32 data_020a4b68;
}
void func_02042f68(int, unsigned char *);
namespace {
OSThread mainThread, worker;
u32 workerStack[512];
int workerLock;
volatile unsigned workerStep;
void waitForBackup(void *) {
    workerStep = 1;
    CARD_LockBackup(workerLock);
    workerStep = 2;
    CARD_UnlockBackup(workerLock);
}
void callback(void *context) { ++*(unsigned *)context; }
bool equal(const char *a, const char *b, unsigned bytes) {
    for (unsigned i = 0; i < bytes; ++i) if (a[i] != b[i]) return false;
    return true;
}
}
extern "C" void sm64ds_backup_probe(void *context) {
    auto &out = *(BackupProbeResult *)context;
    char source[68], result[68];
    for (unsigned i = 0; i < sizeof source; ++i) source[i] = (char)(i * 73 + 19);
    if (out.phase == 0) {
        mainThread.id = 0; mainThread.priority = 16; mainThread.state = OS_THREAD_STATE_READY;
        OSi_ThreadInfo.current = &mainThread; OSi_ThreadInfo.list = &mainThread;
        OSi_ThreadInfo.entry[0] = &mainThread; OSi_ThreadInfo.max_entry = OS_THREAD_MAX_NUM;
        unsigned char magic[9] = "ds mario";
        func_02042f68(0xd01, magic);
        out.capacity = CARD_GetBackupTotalSize(); out.type = CARD_GetCurrentBackupType();
        out.pointerBytes = sizeof(void *);
        out.blank = SaveData::ReadDataFromCart(result, sizeof result, 1) == 2;
        int locks[48];
        for (unsigned i = 0; i < 48; ++i) { locks[i] = OS_GetLockID(); out.lockCount += locks[i] == 0x40 + (int)i; }
        out.lockExhausted = OS_GetLockID() == -3;
        OS_ReleaseLockID(locks[17]);
        out.lockReused = OS_GetLockID() == locks[17];
        for (auto lock : locks) OS_ReleaseLockID(lock);
        const int first = OS_GetLockID(); workerLock = OS_GetLockID();
        CARD_LockBackup(first); CARD_LockBackup(first);
        OS_CreateThread(&worker, waitForBackup, 0, workerStack + 512, sizeof workerStack, 15);
        OS_WakeupThreadDirect(&worker);
        out.lockWaited = workerStep == 1 && worker.state == OS_THREAD_STATE_WAITING;
        CARD_UnlockBackup(first);
        out.lockNested = workerStep == 1 && worker.state == OS_THREAD_STATE_WAITING;
        CARD_UnlockBackup(first);
        OS_JoinThread(&worker);
        out.lockWoke = workerStep == 2 && OS_IsThreadTerminated(&worker);
        OS_ReleaseLockID(first); OS_ReleaseLockID(workerLock);
        int lock = OS_GetLockID(); CARD_LockBackup(lock);
        out.bounds = func_02060484(8192, source, 1, 0, 0, 0) == 0
            && func_02060558(0xffffffff, result, 1, 0, 0, 0) == 0
            && func_02060484(8192, source, 0, 0, 0, 0) == 1
            && SaveData::SaveDataToCart(source, sizeof source, 32) == 1
            && SaveData::ReadDataFromCart(result, sizeof result, 32) == 1;
        unsigned callbacks = 0;
        const int accepted = func_02060558(8192, result, 1, callback, &callbacks, 1);
        out.async = accepted == 1 && callbacks == 1 && CARDi_WaitAsync() == 0;
        const int completed = func_02060558(0, result, 1, callback, &callbacks, 1);
        out.async &= completed == 1 && callbacks == 2 && CARDi_WaitAsync() == 1;
        CARD_UnlockBackup(lock); OS_ReleaseLockID(lock);
        out.write = SaveData::SaveDataToCart(source, sizeof source, 1) == 0;
        out.read = SaveData::ReadDataFromCart(result, sizeof result, 1) == 0 && equal(source, result, sizeof source);
    } else if (out.phase == 1) {
        char wrong = source[0] ^ 0x40;
        int lock = OS_GetLockID(); CARD_LockBackup(lock);
        func_02060484(128 + 10, &wrong, 1, 0, 0, 0);
        CARD_UnlockBackup(lock); OS_ReleaseLockID(lock);
        out.mirror = SaveData::ReadDataFromCart(result, sizeof result, 1) == 0 && equal(source, result, sizeof source);
        lock = OS_GetLockID(); CARD_LockBackup(lock);
        func_02060484(4096 + 128 + 10, &wrong, 1, 0, 0, 0);
        CARD_UnlockBackup(lock); OS_ReleaseLockID(lock);
        out.corrupt = SaveData::ReadDataFromCart(result, sizeof result, 1) == 1;
        out.write &= SaveData::SaveDataToCart(source, sizeof source, 1) == 0;
    } else {
        out.persisted = SaveData::ReadDataFromCart(result, sizeof result, 1) == 0 && equal(source, result, sizeof source);
    }
}
