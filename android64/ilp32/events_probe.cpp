#include "nitro/os/alarm.h"
#include "nitro/os/tick.h"
#include "nitro/os/interrupt.h"
#include "nitro/os/system.h"
#include "nitro/hw/registers.h"
extern "C" {
u16 data_020a642c;
u32 sm64ds_pump_alarms();
u32 sm64ds_interrupt_state();
}
struct Result { u32 sequence, cancelled, deferred, delivered, repeat, masks, tick; };
static Result *result;
static void mark(void *value) { result->sequence = result->sequence * 16 + (u32)value; }
extern "C" void sm64ds_events_probe(void *argument) {
    result = (Result *)argument;
    OS_InitTick(); OS_InitAlarm(); REG_IME = 1;
    OSAlarm first{}, second{}, cancelled{};
    OS_CreateAlarm(&first); OS_CreateAlarm(&second); OS_CreateAlarm(&cancelled);
    OS_SetAlarm(&second, 2000, mark, (void *)2);
    OS_SetAlarm(&first, 1000, mark, (void *)1);
    OS_SetAlarm(&cancelled, 500, mark, (void *)15);
    OS_CancelAlarm(&cancelled);
    result->cancelled = cancelled.handler == 0;
    const OSIntrMode both = OS_DisableInterrupts_IrqAndFiq();
    OS_EnableInterrupts();
    result->masks = sm64ds_interrupt_state() == 0x40;
    OS_DisableInterrupts(); OS_RestoreInterrupts((OSIntrMode)0);
    result->masks &= sm64ds_interrupt_state() == 0x40;
    OS_RestoreInterrupts_IrqAndFiq(both);
    const OSIntrMode saved = OS_DisableInterrupts();
    const s64 start = OS_GetTick();
    OS_SpinWait(2000000);
    result->tick = (u32)(OS_GetTick() - start);
    result->deferred = sm64ds_pump_alarms() == 0 && result->sequence == 0;
    OS_RestoreInterrupts(saved);
    result->delivered = sm64ds_pump_alarms();
    OS_SetAlarm(&first, 0, mark, (void *)3);
    result->repeat = sm64ds_pump_alarms() == 1 && first.handler == 0;
}
