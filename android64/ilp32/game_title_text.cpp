// Chinese ov007 text: the retail title uses the same 1bpp half-glyph atlas
// as Message, with two-byte glyph tokens and two halves for Chinese glyphs.
#include "types.h"
extern "C" {
extern const u8 sm64ds_ique_font_1bpp[];
extern u8 data_0208f074[];
extern s32 data_ov007_02102dd8, data_ov007_02103464, data_ov007_02103468;
extern u32 *data_ov007_02103478[3];
extern s32 data_ov007_020d7a5c[3];
extern u32 data_ov007_020d7ac4[16];
[[noreturn]] void sm64ds_platform_panic(u32);
}
namespace {
int halfWidth(u32 half) {
    if (half & 0x8000) return 6;
    if (half == 0xa2) return 12;
    return half < 200 ? data_0208f074[half >> 1] : (half & 1) ? 4 : 8;
}
int glyphWidth(u32 glyph) {
    if (glyph & 0x8000) return 6;
    return halfWidth(glyph * 2) + (glyph >= 100 ? halfWidth(glyph * 2 + 1) : 0);
}
void drawHalf(int plane, u32 half) {
    int width = halfWidth(half);
    if ((half & 0x8000) || half == 0xa2) { data_ov007_02103464 += width; return; }
    if (half >= 2822 || (u32)plane >= 3 || !data_ov007_02103478[plane]) sm64ds_platform_panic(760);
    int position = data_ov007_02103464;
    const int adjust = half == 1 ? 2 : 0;
    width -= adjust; position += adjust; data_ov007_02103464 = position;
    if (position >= 256 - width) return;
    if (position < 0 || data_ov007_02103468 < 0) sm64ds_platform_panic(761);
    const u32 offset = (position / 8 + data_ov007_02103468 * 32) * 32;
    if (offset + 32 * 32 + 32 + (position % 8 ? 32 : 0) > (u32)data_ov007_020d7a5c[plane]) sm64ds_platform_panic(762);
    u32 *out = data_ov007_02103478[plane] + offset / 4;
    const u8 *source = sm64ds_ique_font_1bpp + half * 16;
    const int color = half == 0xa8 || half == 0xa4 ? 13 : data_ov007_02102dd8;
    if ((u32)color >= 16) sm64ds_platform_panic(763);
    const u32 shift = (position & 7) * 4, keep = shift ? (1u << shift) - 1 : 0;
    for (u32 row = 0; row < 16; ++row) {
        u32 pixels = 0;
        for (u32 bit = 0; bit < 8; ++bit) if (source[row] & (0x80 >> bit)) pixels |= 15u << (bit * 4);
        pixels &= data_ov007_020d7ac4[color];
        *out = (*out & keep) | (pixels << shift);
        if (shift) out[8] = (out[8] & ~keep) | (pixels >> (32 - shift));
        ++out; if (row == 7) out += 0xf8;
    }
    data_ov007_02103464 += width;
}
}
void MenuText_DrawGlyph(int plane, int glyph) {
    if (glyph & 0x8000) { drawHalf(plane, 0x8000); return; }
    if ((u32)glyph >= 1411) sm64ds_platform_panic(764);
    drawHalf(plane, glyph * 2);
    if (glyph >= 100) drawHalf(plane, glyph * 2 + 1);
}
void MenuText_DrawString(int plane, u8 *text, int mode) {
    const int origin = data_ov007_02103464;
    for (;;) {
        u16 line[128]; unsigned count = 0; int width = 0;
        while (*text != 0xfd && *text != 0xff) {
            u16 glyph;
            if (*text == 0xfc) { glyph = 0x8000; ++text; }
            else { glyph = (text[0] << 8) | text[1]; text += 2; }
            if (count >= 128) sm64ds_platform_panic(765);
            line[count++] = glyph; width += glyphWidth(glyph);
        }
        data_ov007_02103464 = mode == 0 ? origin - width / 2 : mode == 2 ? origin - width : origin;
        for (unsigned i = 0; i < count; ++i) MenuText_DrawGlyph(plane, line[i]);
        if (*text++ == 0xff) return;
        data_ov007_02103464 = origin; data_ov007_02103468 += 2;
    }
}
