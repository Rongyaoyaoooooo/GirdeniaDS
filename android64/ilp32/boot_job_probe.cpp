#include "AsyncJob.h"
#include "Memory.h"
#include "Heap.h"
#include "nitro/fs/archive.h"
#include "nitro/os/thread.h"
#include "private/watchdog_alarm.h"
#include "../build/ilp32/filesystem-fixtures.h"
#include "../build/ilp32/font-expected.h"
extern "C" {
void sm64ds_game_platform_init();
int func_0201a1bc();
extern OSThread data_0209d5b8;
extern u16 *data_0209d3b8;
extern int data_0209d3b0;
extern void *data_0209d518;
extern u8 data_0209d4f8;
void sm64ds_audio_snapshot(u32);
u32 sm64ds_pump_alarms();
struct OverlaySlot { u32 id, start, size; };
extern OverlaySlot data_0209d3c4[12];
}
void func_020133bc();
struct Result {
    u32 jobStarted, pending, completed, resumes, fileCount, fileIdsMatched, cacheReleased;
    u32 stackReleased, mainRestored, watchdogRestored, moduleZeroUnloaded, moduleOneLoaded;
    u32 primaryFont, secondaryFont, audio[10];
};
static u32 crc32(const u8 *data, u32 bytes) {
    u32 crc = ~0u;
    while (bytes--) { crc ^= *data++; for (unsigned i = 0; i < 8; ++i) crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1))); }
    return ~crc;
}
extern "C" void sm64ds_boot_job_probe(void *context) {
    auto &out = *(Result *)context;
    sm64ds_game_platform_init();
    // This component enters the actual BOOT job. Its watchdog is constructed
    // using the original constructor body; unrelated scene ctors are not run.
    func_0201aa18(&data_0209d574);
    func_020133bc();
    OSThread *mainThread = OSi_ThreadInfo.current;
    out.jobStarted = func_0201a244(func_0201a2f8, 0, 15, 0, 0x1000) == 0;
    out.pending = !func_0201a1bc();
    while (!func_0201a1bc() && out.resumes < 32) {
        ++out.resumes; sm64ds_pump_alarms();
        // Asset initialization deliberately drops its priority to 31. Join
        // uses the real SDK wait queue, allowing that lower-priority job to run
        // and wake the main thread on exit; repeated wake calls cannot do so.
        OS_JoinThread(&data_0209d5b8);
    }
    out.completed = func_0201a1bc();
    out.fileCount = data_0209d3b0;
    if (out.fileCount == sizeof(expectedFiles) / sizeof(expectedFiles[0]))
        for (u32 i = 0; i < out.fileCount; ++i) out.fileIdsMatched += data_0209d3b8[i] == expectedFiles[i].id;
    FSArchive *archive = FS_FindArchive("rom", 3);
    out.cacheReleased = archive && !archive->load_mem;
    out.stackReleased = !data_0209d518 && !data_0209d4f8;
    out.mainRestored = OSi_ThreadInfo.current == mainThread && mainThread->priority == 16;
    out.watchdogRestored = data_0209d574.suspended && !data_0209d574.alarm.handler && data_0209d574.base > 0;
    out.moduleZeroUnloaded = 1;
    for (auto &slot : data_0209d3c4) {
        if (slot.id == 0) out.moduleZeroUnloaded = 0;
        if (slot.id == 1) ++out.moduleOneLoaded;
    }
    out.primaryFont = crc32((const u8 *)0x06000000, primaryFontBytes) == primaryFontCrc;
    out.secondaryFont = crc32((const u8 *)0x06008000, secondaryFontBytes) == secondaryFontCrc;
    sm64ds_audio_snapshot((u32)out.audio);
}
