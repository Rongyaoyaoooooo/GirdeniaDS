#include "Message.h"
#include "MessageBank.h"
#include "nitro/fs/file.h"
#include "nitro/os/thread.h"
#include "Heap.h"
#include "Memory.h"
#include "../build/ilp32/message-fixtures.h"
extern "C" {
OSThreadInfo OSi_ThreadInfo;
OSThread OSi_IdleThread;
OSThread **OSi_CurrentThreadPtr = &OSi_ThreadInfo.current;
OSSwitchThreadCallback OSi_SystemCallbackInSwitchThread;
FSArchive *data_0209d3b4;
void *data_0209d3c0;
extern const char data_0208edf8[] = "LZ77";
extern const char data_0208eb8c[] = "myFS_OpenFile";
[[noreturn]] void sm64ds_platform_panic(u32);
int func_0203d7d4(int) { sm64ds_platform_panic(760); }
u32 sm64ds_ique_expand_half(u32, u32, u32, u32 *);
u32 sm64ds_ique_half_width(u32);
u8 *data_0209d6f4, *data_0209d6f0;
u8 data_0209d678, data_0209d6a4, data_0209d6b0, data_0209d6b4, data_0209d6bc;
u8 data_0209d65c, data_0209d6b8, data_0209d69c, data_0209d6a0;
u8 gMsgBoxStyle, gMsgChoiceLine, gMsgChoiceIndex, gMsgChoicePositions[4], data_0209d694;
u8 data_0209d710[60];
u32 data_0209d74c[960];
int data_0209d704, data_0209d700;
void *gMessageBankBase, *gMessageBankHeader, *gMessageDataSection, *gMessageEntries, *gMessageInfoSection;
// Isolated empty save fixtures for the original SaveData numeric readers.
u8 data_0209caa0[0x300], data_0209cab4[30];
}
void func_0201b6f8(int);
struct MessageResult { u32 loaded, bankCrc, pointers, messages, glyphCases, glyphCrc, widthChecks, measureChecks, layoutChecks, layoutCrc, heapRestored; };
static u32 crc32(u32 crc, const u8 *data, u32 size) {
    crc = ~crc;
    for (u32 i = 0; i < size; ++i) {
        crc ^= data[i];
        for (u32 bit = 0; bit < 8; ++bit) crc = (crc >> 1) ^ (0xedb88320u & (0u - (crc & 1)));
    }
    return ~crc;
}
static OSThread mainThread;
extern "C" void sm64ds_message_probe(void *context) {
    auto &out = *static_cast<MessageResult *>(context);
    mainThread.id = 0; mainThread.priority = 16; mainThread.state = OS_THREAD_STATE_READY;
    OSi_ThreadInfo.current = &mainThread; OSi_ThreadInfo.list = &mainThread;
    OSi_ThreadInfo.entry[0] = &mainThread; OSi_ThreadInfo.max_entry = OS_THREAD_MAX_NUM;
    Heap *root = Heap::CreateRootHeap((void *)0x30000000, 0x1000000);
    if (!root) return;
    root->SetDefault();
    const u32 freeBefore = root->MaxAllocationUnitSize();
    FS_Init(FS_DMA_NOT_USE);
    Message::LoadText();
    out.loaded = gMessageBankBase != 0;
    if (!out.loaded) return;
    auto *base = static_cast<u8 *>(gMessageBankBase);
    out.bankCrc = crc32(0, base, 65551);
    out.pointers = gMessageBankHeader == base && gMessageInfoSection == base + 0x20
        && gMessageEntries == base + 0x30 && gMessageDataSection == base + 0x1680;
    out.messages = static_cast<MessageInfoSection *>(gMessageInfoSection)->messageCount;
    u32 rows[16];
    for (u32 half = 0; half < 2822; ++half) for (u32 style = 0; style < 2; ++style) for (u32 shift = 0; shift < 8; ++shift) {
        const u32 width = sm64ds_ique_expand_half(half, style, shift, rows);
        out.glyphCrc = crc32(out.glyphCrc, reinterpret_cast<u8 *>(rows), sizeof(rows));
        ++out.glyphCases;
        if (half >= 200) out.widthChecks += width == ((half & 1) ? 4 : 8);
    }
    out.widthChecks += sm64ds_ique_half_width(0x80a2) == 6;
    for (const auto &line : chineseLines) {
        auto *text = static_cast<u8 *>(gMessageDataSection) + 8 + line.offset;
        data_0209d6f4 = text; func_0201b6f8(0);
        out.measureChecks += data_0209d6b0 == line.smallWidth && data_0209d6f4 == text;
        func_0201b6f8(1);
        out.measureChecks += data_0209d6b0 == line.largeWidth && data_0209d6f4 == text;
        for (u32 shift = 0; shift < 8; ++shift) {
            data_0209d65c = shift; data_0209d6b8 = 0; data_0209d69c = 0; data_0209d6b4 = 0;
            data_0209d6f0 = base + 0x30 + line.message * 8;
            data_0209d6f4 = text; gMsgBoxStyle = 0;
            Message::LayoutLine();
            out.layoutChecks += data_0209d6b0 == line.smallWidth && data_0209d704 == data_0209d6a4 * 16;
            out.layoutCrc = crc32(out.layoutCrc, reinterpret_cast<u8 *>(data_0209d74c), sizeof(data_0209d74c));
        }
    }
    Memory::Deallocate(gMessageBankBase);
    out.heapRestored = root->MaxAllocationUnitSize() == freeBefore;
}
