// Shared native platform bring-up, before the game's static constructors.
#include "Heap.h"
#include "Memory.h"
#include "nitro/fs/file.h"
#include "nitro/os/thread.h"
#include "nitro/os/tick.h"
#include "nitro/os/alarm.h"
#include "nitro/os/interrupt.h"
#include "nitro/hw/registers.h"
#include "nitro/os/systemWork.h"
extern "C" {
OSThreadInfo OSi_ThreadInfo;
OSThread **OSi_CurrentThreadPtr = &OSi_ThreadInfo.current;
OSSwitchThreadCallback OSi_SystemCallbackInSwitchThread;
extern Heap *GAME_HEAP_PTR;
extern Heap *data_020a0e9c;
extern int GXi_DmaId;
extern u8 data_020a0f00, data_020a0f04, data_020a0f08;
void GX_InitGXState();
void sm64ds_game_overlays_init();
[[noreturn]] void sm64ds_platform_panic(u32);
}
static OSThread nativeMainThread;
extern "C" void sm64ds_game_platform_init() {
    // The host thread already runs on its guarded low-address stack. Register
    // that live thread with the original SDK; worker contexts use native HAL.
    nativeMainThread.id = 0; nativeMainThread.priority = 16;
    nativeMainThread.state = OS_THREAD_STATE_READY;
    OSi_ThreadInfo.current = &nativeMainThread; OSi_ThreadInfo.list = &nativeMainThread;
    OSi_ThreadInfo.entry[0] = &nativeMainThread; OSi_ThreadInfo.max_entry = OS_THREAD_MAX_NUM;
    Heap *root = Heap::CreateRootHeap((void *)0x30000000, 0x1000000);
    if (!root) sm64ds_platform_panic(720);
    root->SetDefault(); data_020a0e9c = root;
    Heap::InitializeGameHeap(0x3b000, root);
    if (!GAME_HEAP_PTR) sm64ds_platform_panic(721);
    OS_InitIrqTable(); OS_InitTick(); OS_InitAlarm(); REG_IME = 1;
    FS_Init(FS_DMA_NOT_USE);
    sm64ds_game_overlays_init();
    GXi_DmaId = -1; GX_InitGXState();
    // ASMC uses language selector 5 for Chinese (replacing EU Spanish).
    // The native single-player session owns these values, without DS wireless.
    data_020a0f00 = 5; data_020a0f04 = 0; data_020a0f08 = 1;
    // Nitro firmware uses language 6 for Chinese; the game's separate owner
    // selector above uses 5. ASMC's ov007 initializer independently forces
    // its Chinese menu column 4; the VFS regional patch preserves that step.
    OS_GetSystemWork()->nvramUserInfo[0x64] = 6;
}
