#include "nitro/os/thread.h"
#include "Heap.h"
#include "Memory.h"
#include "AsyncJob.h"
#include "../build/ilp32/font-expected.h"

extern "C" {
OSThreadInfo OSi_ThreadInfo;
OSThread **OSi_CurrentThreadPtr = &OSi_ThreadInfo.current;
OSSwitchThreadCallback OSi_SystemCallbackInSwitchThread;
unsigned char data_0209d4f8;
void *data_0209d518;
OSThread data_0209d5b8;
int func_0201a1bc();
void DecompressLZ16(const void *, void *);
struct BootFixture { const u8 *compressed; const u8 *expanded; u32 bytes; };
extern const BootFixture sm64ds_boot_fixtures[3];
u32 sm64ds_asset_count();
u32 sm64ds_asset_handle_at(u32 index);
u32 sm64ds_asset_metadata(u32 handle, u32 output);
void *LoadFile(int);
int LoadFileAt(int, int);
int func_02018270(u32, int, int);
void LoadFont(unsigned char);
}
static OSThread mainThread, workerThread;
static unsigned char originalStack[0x1000] __attribute__((aligned(16)));

struct SchedulerResult {
    u32 entered, steps, localChecks, workerStack, terminated, mainRestored, idReleased;
    u32 floatingTimesTwo;
    u32 heapReady, asyncStarted, asyncPending, synchronousNested, resourcesChecked, resourceBytes;
    u32 asyncDone, stackReleased, heapRestored;
    u32 assetsExpected, assetsVerified, assetsHeapPointers, fontPrimaryChecked, fontSecondaryChecked;
    u32 fontGlobalsReset, fileJobDone, fileJobHeapRestored;
    u32 rawPrefixChecked, rawFullReadChecked;
};
static SchedulerResult *output;
extern u8 data_0209d660;
extern s16 data_0209d6d4;
extern u8 data_0209d698;
static u32 crc32(const u8 *data, u32 size) {
    u32 crc = 0xffffffffu;
    for (u32 i = 0; i < size; ++i) {
        crc ^= data[i];
        for (unsigned bit = 0; bit < 8; ++bit) crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1)));
    }
    return ~crc;
}
static void readNativeFiles(int) {
    output->assetsExpected = sm64ds_asset_count();
    for (u32 i = 0; i < output->assetsExpected; ++i) {
        const u32 handle = sm64ds_asset_handle_at(i);
        u32 info[4];
        if (!sm64ds_asset_metadata(handle, (u32)info)) return;
        if (info[2] && !output->rawPrefixChecked) {
            u8 prefix[16];
            for (unsigned j = 0; j < 16; ++j) prefix[j] = 0xa5;
            bool prefixOk = func_02018270(handle, (int)prefix, 8) == 8;
            prefixOk = prefixOk && prefix[0] == 'L' && prefix[1] == 'Z' && prefix[2] == '7'
                && prefix[3] == '7' && prefix[4] == 0x10;
            for (unsigned j = 8; j < 16; ++j) prefixOk = prefixOk && prefix[j] == 0xa5;
            output->rawPrefixChecked = prefixOk;
            auto *raw = static_cast<u8 *>(Memory::Allocate(info[0] + 8));
            if (!raw) return;
            for (unsigned j = 0; j < 8; ++j) raw[info[0] + j] = 0xa5;
            bool rawOk = LoadFileAt((int)handle, (int)raw) == (int)info[0];
            for (unsigned j = 0; j < 8; ++j) rawOk = rawOk && raw[j] == prefix[j]
                && raw[info[0] + j] == 0xa5;
            output->rawFullReadChecked = rawOk;
            Memory::Deallocate(raw);
        }
        auto *file = static_cast<u8 *>(LoadFile(handle));
        if (!file) return;
        output->assetsHeapPointers += (u32)file >= 0x30000000 && (u32)file < 0x31000000;
        output->assetsVerified += crc32(file, info[1]) == info[3];
        Memory::Deallocate(file);
        if ((i & 63) == 63) OS_SleepThread(0);
    }
    data_0209d660 = 0x55; data_0209d6d4 = 37;
    LoadFont(0);
    output->fontPrimaryChecked = crc32((const u8 *)0x06000000, primaryFontBytes) == primaryFontCrc;
    output->fontSecondaryChecked = crc32((const u8 *)0x06008000, secondaryFontBytes) == secondaryFontCrc;
    output->fontGlobalsReset = data_0209d660 == 0 && data_0209d6d4 == -1 && data_0209d698 == 0;
}

static void nestedWork(int value) { output->synchronousNested += value == 0x29; }
static void loadBootResources(int value) {
    if (value != 0x64) return;
    for (unsigned resource = 0; resource < 3; ++resource) {
        const BootFixture &fixture = sm64ds_boot_fixtures[resource];
        auto *expanded = static_cast<u8 *>(Memory::Allocate(fixture.bytes));
        if (!expanded) return;
        DecompressLZ16(fixture.compressed, expanded);
        bool equal = true;
        for (unsigned offset = 0; offset < fixture.bytes; ++offset)
            if (expanded[offset] != fixture.expanded[offset]) equal = false;
        output->resourcesChecked += equal;
        output->resourceBytes += fixture.bytes;
        Memory::Deallocate(expanded);
        OS_SleepThread(0);
    }
}

static void worker(void *argument) {
    volatile u32 sentinel = 0xabcdef01;
    output->entered = (u32)argument == 0x12345678;
    output->workerStack = (u32)&sentinel;
    double floating = ((u32)argument & 3) + 1.5;
    for (u32 step = 0; step < 4; ++step) {
        floating = floating * 2 + 0.5;
        output->steps++;
        OS_SleepThread(0);
        output->localChecks += sentinel == (0xabcdef01u + step);
        sentinel++;
    }
    output->floatingTimesTwo = (u32)(floating * 2);
}

extern "C" void sm64ds_scheduler_probe(void *context) {
    output = static_cast<SchedulerResult *>(context);
    mainThread.id = 0; mainThread.priority = 16; mainThread.state = OS_THREAD_STATE_READY;
    OSi_ThreadInfo.current = &mainThread; OSi_ThreadInfo.list = &mainThread;
    OSi_ThreadInfo.entry[0] = &mainThread; OSi_ThreadInfo.max_entry = OS_THREAD_MAX_NUM;
    OS_CreateThread(&workerThread, worker, (void *)0x12345678,
                    originalStack + sizeof(originalStack), sizeof(originalStack), 3);
    for (unsigned resume = 0; resume < 5; ++resume) OS_WakeupThreadDirect(&workerThread);
    output->terminated = OS_IsThreadTerminated(&workerThread);
    output->mainRestored = OSi_ThreadInfo.current == &mainThread;
    output->idReleased = OSi_ThreadInfo.entry[workerThread.id] == 0;
    Heap *root = Heap::CreateRootHeap((void *)0x30000000, 0x1000000);
    if (!root) return;
    root->SetDefault();
    output->heapReady = 1;
    const u32 freeBefore = root->MaxAllocationUnitSize();
    output->asyncStarted = func_0201a244(loadBootResources, 0x64, 3, 0, 0x1000) == 0;
    output->asyncPending = func_0201a1bc() == 0;
    func_0201a244(nestedWork, 0x29, 3, 0, 0x1000);
    for (unsigned resume = 0; resume < 4 && !func_0201a1bc(); ++resume)
        OS_WakeupThreadDirect(&data_0209d5b8);
    output->asyncDone = func_0201a1bc();
    output->stackReleased = data_0209d518 == 0 && data_0209d4f8 == 0;
    output->heapRestored = freeBefore == root->MaxAllocationUnitSize();
    func_0201a244(readNativeFiles, 0, 3, 0, 0x1000);
    for (unsigned resume = 0; resume < 50 && !func_0201a1bc(); ++resume)
        OS_WakeupThreadDirect(&data_0209d5b8);
    output->fileJobDone = func_0201a1bc();
    output->fileJobHeapRestored = freeBefore == root->MaxAllocationUnitSize();
}
