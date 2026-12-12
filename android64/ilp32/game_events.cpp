// The original SDK owns alarm ordering and interrupt registration. Android
// supplies monotonic time; delivery occurs on the game's cooperative thread.
#include "nitro/os/alarm.h"
#include "nitro/os/interrupt.h"
#include "nitro/os/system.h"
#include "nitro/os/thread.h"
#include "nitro/hw/registers.h"
extern "C" {
u64 sm64ds_clock_ticks();
u32 sm64ds_interrupt_state();
void OSi_ArrangeTimer();
void OSi_SetTimerReserved(int);
OSIrqFunction OS_IRQTable[OS_IRQ_TABLE_MAX];
OSIrqCallbackInfo OSi_IrqCallbackInfo[OSi_IRQCALLBACK_NUM];
OSThreadQueue OSi_IrqThreadQueue;
// The SDK expresses its IRQ check/stack region relative to this linker base.
// Native storage keeps those data addresses below 4 GiB without a CPU DTCM.
u8 SDK_AUTOLOAD_DTCM_START[0x4000] __attribute__((aligned(0x4000)));
void OS_EnableDTCM() {
    // Native scratch storage is ordinary permanently mapped memory. There is
    // no privileged cache enable to perform; publish preceding writes.
    __atomic_thread_fence(__ATOMIC_SEQ_CST);
}
u32 OS_GetDTCMAddress() { return (u32)SDK_AUTOLOAD_DTCM_START; }
u16 OSi_UseAlarm;
struct AlarmQueue { OSAlarm *head, *tail; } OSi_AlarmQueue;
static u64 tickEpoch;
static bool tickReady;
void OS_InitTick() {
    if (tickReady) return;
    tickEpoch = sm64ds_clock_ticks();
    tickReady = true;
    OSi_SetTimerReserved(0);
}
s64 OS_GetTick() { return sm64ds_clock_ticks() - tickEpoch; }
int OS_GetTickLo() { return (u16)OS_GetTick(); }
// No host signal may enter guest code on a foreign stack. The frame/event loop
// calls this at safe points. Disabled IRQs defer delivery without dropping it.
u32 sm64ds_pump_alarms() {
    if ((sm64ds_interrupt_state() & 0x80) || !(REG_IME & 1)) return 0;
    u32 count = 0;
    while (OSi_AlarmQueue.head && (REG_IE & OS_IE_TIMER1)
           && OSi_AlarmQueue.head->fire <= (u64)OS_GetTick()) {
        const OSIntrMode saved = OS_DisableInterrupts();
        OSi_ArrangeTimer();
        OS_RestoreInterrupts(saved);
        ++count;
        // A callback that continually schedules zero-delay work must yield to
        // the frame loop, retaining the remaining queued alarms.
        if (count == 256) break;
    }
    return count;
}
}
