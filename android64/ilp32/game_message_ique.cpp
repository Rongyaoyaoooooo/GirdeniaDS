// ASMC's message glyph boundary: 16-bit stream IDs, a 1bpp 8x16 half-glyph
// atlas, and the original Message globals/compositors/state machine.
#include "Message.h"
#include "MessageBank.h"
#include "nitro/fs/file.h"
#include "Memory.h"
#include "SaveData.h"
extern "C" {
extern const u8 sm64ds_ique_font_1bpp[];
extern const u16 sm64ds_ique_menu_glyphs[42];
extern const u16 sm64ds_ique_digits[10];
extern const u8 sm64ds_ique_button_halves[8];
extern u8 data_0208f074[256], data_0208f174[256];
extern u32 data_0208eecc[8];
extern u8 *data_0209d6f4;
extern u8 data_0209d678, data_0209d6a4, data_0209d6b0, data_0209d6b4, data_0209d6bc;
extern u8 gMsgBoxStyle, gMsgChoiceLine, gMsgChoiceIndex, gMsgChoicePositions[], data_0209d694;
extern u8 data_0209d710[];
extern u32 data_0209d74c[];
extern int data_0209d704;
extern void *gMessageBankBase;
void *func_0201834c(FSFile *, int);
[[noreturn]] void sm64ds_platform_panic(u32);
}
extern u8 NumStars();
extern int func_020138dc();

extern "C" u32 sm64ds_ique_half_width(u32 half) {
    if (half & 0x8000) return 6;
    if (half < 200) return data_0208f074[half >> 1];
    return (half & 1) ? 4 : 8;
}
extern "C" u32 sm64ds_ique_menu_index(u32 glyph) {
    if (glyph < 100) return glyph;
    for (u32 i = 0; i < 42; ++i) if (sm64ds_ique_menu_glyphs[i] == glyph) return 0x90 + i;
    return 0x90 + 42; // The retail large-font path's explicit fallback slot.
}
extern "C" u32 sm64ds_ique_expand_half(u32 half, u32 style, u32 shift, u32 *destination) {
    const u32 index = half & 0x7fff;
    if (index >= 1411 * 2 || style >= 8 || shift >= 8) sm64ds_platform_panic(750);
    const u8 *glyph = sm64ds_ique_font_1bpp + index * 16;
    for (u32 row = 0; row < 16; ++row) {
        u32 pixels = 0;
        for (u32 bit = 0; bit < 8; ++bit)
            if (glyph[row] & (0x80 >> bit)) pixels |= 0xfu << (bit * 4);
        pixels &= data_0208eecc[style];
        destination[row] = shift ? (pixels << (shift * 4)) | (pixels >> ((8 - shift) * 4)) : pixels;
    }
    return sm64ds_ique_half_width(half);
}
extern "C" void sm64ds_ique_add_half(u32 half) {
    if (data_0209d704 < 0 || data_0209d704 > 0x3c0 - 16 || data_0209d6a4 >= 0x3c)
        sm64ds_platform_panic(751);
    const u32 width = sm64ds_ique_expand_half(half, gMsgBoxStyle, data_0209d678,
                                            data_0209d74c + data_0209d704);
    data_0209d704 += 16;
    data_0209d710[data_0209d6a4++] = width;
    data_0209d678 = (data_0209d678 + width) & 7;
    data_0209d6b0 += width;
}
// Remaining explicit glyph calls are converted to ASMC half IDs by the VFS
// patch. The full text stream calls sm64ds_ique_add_half without narrowing.
void Message::AddChar(u8 half) { sm64ds_ique_add_half(half); }

void Message::AddChoice() {
    const u32 mode = (data_0209d6f4[3] << 8) | data_0209d6f4[4];
    if (mode == 0) { gMsgChoiceLine = data_0209d6b4; return; }
    if (mode > 3) return;
    if (gMsgChoiceIndex >= 4) sm64ds_platform_panic(752);
    gMsgChoicePositions[gMsgChoiceIndex++] = mode == 1 ? data_0209d6b0 : data_0209d6b4;
    sm64ds_ique_add_half(0xa2);
    data_0209d694 = mode;
}
void func_0201aca4() {
    const u8 *state = data_0209d6f4;
    if (((state[3] << 8) | state[4]) != 0) return;
    u8 number = 0;
    if (state[5] == 0) number = state[6] - NumStars();
    else if (state[5] == 1) number = func_020138dc();
    else if (state[5] == 2) number = state[6] - SaveData::NumGlowingRabbitsFound();
    bool leading = false;
    const u32 places[3] = {100, 10, 1};
    for (u32 i = 0; i < 3; ++i) {
        const u32 digit = number / places[i];
        if (digit || leading || i == 2) { sm64ds_ique_add_half(sm64ds_ique_digits[digit]); leading = true; }
        number %= places[i];
    }
}
void Message::AddCharPair() {
    const u32 index = (data_0209d6f4[3] << 8) | data_0209d6f4[4];
    if (index >= 8) sm64ds_platform_panic(753);
    sm64ds_ique_add_half(sm64ds_ique_button_halves[index]);
    sm64ds_ique_add_half(sm64ds_ique_button_halves[index] + 2);
}
extern "C" void (*MSG_GEN_TEXT_FUNCS[3])() = {func_0201aca4, Message::AddChoice, Message::AddCharPair};

void func_0201b6f8(int largeFont) {
    const u8 *cursor = data_0209d6f4;
    data_0209d6a4 = data_0209d6b0 = 0;
    for (;;) {
        const u8 high = *cursor++;
        if (high == 0xff) { data_0209d6bc = 8; return; }
        if (high == 0xfd) { data_0209d6bc = 2; return; }
        if (high == 0xfe) continue; // Matches the retail centered-line measure path.
        if (high == 0xfc) data_0209d6b0 += largeFont ? 8 : 6;
        else {
            const u32 glyph = (high << 8) | *cursor++;
            data_0209d6b0 += largeFont ? data_0208f174[sm64ds_ique_menu_index(glyph)]
                : glyph < 100 ? data_0208f074[glyph] : 12;
        }
        data_0209d6a4++;
    }
}

void Message::LoadText() {
    // ASMC's language-5 branch uses its extra 0x436 handle (msg_data_zh).
    // Resolve by path because the reconstructed source's handle 0x436 belongs
    // to another resource; the persistent source-handle table must not shift.
    FSFile file;
    FS_InitFile(&file);
    if (!FS_OpenFile(&file, "rom:/data/message/msg_data_zh.bin")) sm64ds_platform_panic(754);
    u8 prefix[8];
    if (FS_ReadFile(&file, prefix, 8) != 8 || !FS_SeekFile(&file, 0, FS_SEEK_SET)) sm64ds_platform_panic(755);
    const u32 decoded = (prefix[5] | (prefix[6] << 8) | (prefix[7] << 16));
    if (prefix[0] != 'L' || prefix[1] != 'Z' || prefix[2] != '7' || prefix[3] != '7'
        || prefix[4] != 0x10 || decoded != 65551) sm64ds_platform_panic(756);
    gMessageBankBase = func_0201834c(&file, 1);
    if (!gMessageBankBase) sm64ds_platform_panic(757);
    const auto *header = static_cast<const MessageBankHeader *>(gMessageBankBase);
    const auto *info = reinterpret_cast<const MessageInfoSection *>(static_cast<const u8 *>(gMessageBankBase) + 0x20);
    if (header->sectionCount != 2 || header->unk_10 != 4 || info->messageCount != 711
        || info->sectionSize != 5728) sm64ds_platform_panic(758);
    SetTextGlobals();
}
