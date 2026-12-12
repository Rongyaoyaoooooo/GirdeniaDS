"""Validate ASMC Chinese message/font data and prepare reviewed source seams."""
import argparse
import hashlib
import json
import re
import struct
import sys
import zlib
from pathlib import Path
from compile import BUILD, NDK, ROOT, run
from prepare_boot_data import ROM_SHA256


def function_body(text, signature):
    match = re.search(re.escape(signature) + r"\s*\{", text)
    if not match: raise ValueError("Missing source definition: " + signature)
    start = match.start()
    begin = text.index("{", start)
    depth = 1
    cursor = begin + 1
    while depth:
        if text[cursor] == "{": depth += 1
        elif text[cursor] == "}": depth -= 1
        cursor += 1
    return text[start:cursor]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, required=True)
    args = parser.parse_args()
    blob = args.rom.read_bytes()
    if hashlib.sha256(blob).hexdigest() != ROM_SHA256: raise ValueError("Wrong ASMC cartridge")
    sys.path.insert(0, str(ROOT.parent / "ndspy"))
    import ndspy.rom, ndspy.codeCompression, ndspy.lz10
    rom = ndspy.rom.NintendoDSRom(blob)
    arm = ndspy.codeCompression.decompress(rom.arm9)
    base = rom.arm9RamAddress
    def read(address, count):
        if not base <= address <= base + len(arm) - count: raise ValueError("ARM9 span out of bounds")
        return arm[address - base:address - base + count]
    def literal(instruction, expected):
        opcode, = struct.unpack("<I", read(instruction, 4))
        if opcode & 0x0fff0000 != 0x059f0000: raise ValueError("Expected ARM LDR literal")
        actual, = struct.unpack("<I", read(instruction + 8 + (opcode & 0xfff), 4))
        if actual != expected: raise ValueError("Reviewed ASMC code literal differs")
    # Independent consumers pin the width tables; the half-glyph function pins
    # the atlas. These code addresses are validation only, never runtime jumps.
    for pc, value in [(0x0201c734, 0x0208f360), (0x0201c80c, 0x0209a640),
                      (0x0201c8f4, 0x0209a740), (0x0201c8f8, 0x0209a640),
                      (0x0201ccac, 0x0209a3e4), (0x0201be68, 0x0209a3dc),
                      (0x0201bde0, 0x0209a3d4), (0x0201bddc, 0x0209a3f0),
                      (0x0201c8f0, 0x0209a464)]: literal(pc, value)
    if read(0x0209a3c0, 20) != b"ds mario\0\0\0\0rom\0\n\n\0\0": raise ValueError("Font's independent end anchor differs")
    font = read(0x0208f360, 1411 * 32)
    small, large = read(0x0209a640, 256), read(0x0209a740, 256)
    if not all(1 <= x <= 12 for x in small[:100]) or small[100:102] != b"\1\1" or any(small[102:]):
        raise ValueError("Chinese small-font width schema differs")
    if not all(1 <= x <= 17 for x in large): raise ValueError("Large-font width schema differs")
    menu = struct.unpack("<42H", read(0x0209a464, 84))
    if len(set(menu)) != 42 or not all(100 <= x < 1411 for x in menu): raise ValueError("Menu glyph map differs")
    digits, buttons = read(0x0209a3f0, 20), read(0x0209a3dc, 8)
    if struct.unpack("<10H", digits) != tuple(range(0, 20, 2)): raise ValueError("Digit half-glyph IDs differ")
    if struct.unpack("<3I", read(0x0209a3e4, 12)) != (0x0201bd50, 0x0201bc18, 0x0201be5c):
        raise ValueError("Three reviewed Chinese text handlers differ")
    resource = bytes(rom.files[rom.filenames.idOf("data/message/msg_data_zh.bin")])
    if resource[:4] != b"LZ77": raise ValueError("Chinese bank compression tag differs")
    bank = ndspy.lz10.decompress(resource[4:])
    if len(bank) != 65551 or bank[:8] != b"GSEM1gmb" or bank[0x20:0x24] != b"1FNI":
        raise ValueError("Chinese message container differs")
    info_bytes, count = struct.unpack_from("<IH", bank, 0x24)
    if (info_bytes, count) != (5728, 711): raise ValueError("Chinese message info differs")
    data_start = 0x20 + info_bytes
    if bank[data_start:data_start + 4] != b"1TAD": raise ValueError("Chinese message data header differs")
    glyphs, controls, fixtures = set(), {}, []
    for number in range(count):
        offset, = struct.unpack_from("<I", bank, 0x30 + number * 8)
        cursor = data_start + 8 + offset
        start = cursor
        first_line, first_controls = [], False
        while True:
            if cursor >= len(bank): raise ValueError("Chinese message overruns data")
            high = bank[cursor]
            if high == 255: break
            if high in (252, 253):
                if high == 253 and not first_line: first_line = bank[start:cursor + 1]
                cursor += 1; continue
            if high == 254:
                if cursor + 3 > len(bank): raise ValueError("Truncated escape")
                size, handler = bank[cursor + 1:cursor + 3]
                if size < 3 or cursor + size > len(bank) or not 1 <= handler <= 3: raise ValueError("Invalid Chinese escape")
                controls[handler] = controls.get(handler, 0) + 1
                if not first_line: first_controls = True
                cursor += size; continue
            if cursor + 2 > len(bank): raise ValueError("Truncated double-byte glyph")
            glyph = (high << 8) | bank[cursor + 1]
            if glyph >= 1411: raise ValueError("Glyph exceeds independently bounded atlas")
            glyphs.add(glyph); cursor += 2
        if not first_line: first_line = bank[start:cursor + 1]
        if not first_controls and len(fixtures) < 20:
            widths = [0, 0]; cursor = 0
            while first_line[cursor] not in (253, 255):
                high = first_line[cursor]; cursor += 1
                if high == 252: widths[0] += 6; widths[1] += 8; continue
                glyph = (high << 8) | first_line[cursor]; cursor += 1
                widths[0] += small[glyph] if glyph < 100 else 12
                slot = glyph if glyph < 100 else 0x90 + (menu.index(glyph) if glyph in menu else 42)
                widths[1] += large[slot]
            fixtures.append((number, offset, *widths))
    if max(glyphs) != 1410 or len(glyphs) != 1372: raise ValueError("Message repertoire differs from atlas bound")
    sections = [("sm64ds_ique_font_1bpp", font), ("data_0208f074", small), ("data_0208f174", large),
        ("sm64ds_ique_menu_glyphs", read(0x0209a464, 84)), ("sm64ds_ique_digits", digits),
        ("sm64ds_ique_button_halves", buttons)]
    assembly = []
    for name, payload in sections:
        assembly += [f'.section .rodata.{name},"a",@progbits', '.p2align 2', f'.global {name}', f'.hidden {name}', f'{name}:']
        assembly += ['.byte ' + ','.join(map(str, payload[i:i + 64])) for i in range(0, len(payload), 64)]
    assembly += ['.section .note.GNU-stack,"",%progbits']
    source = BUILD / "message-data.generated.S"
    source.write_text("\n".join(assembly) + "\n", encoding="utf-8")
    compiler = NDK / "toolchains/llvm/prebuilt/windows-x86_64/bin/clang++.exe"
    run([compiler, "--target=aarch64-linux-android30", "-c", source, "-o", BUILD / "message-data.o"], BUILD / "message-data-compile.log")

    patches = {}
    def body_patch(path, signature, transform=None):
        original = function_body((ROOT / "decomp" / path).read_text(encoding="utf-8"), signature)
        after = transform(original) if transform else (signature + ";" if "Message::" not in signature else "/* ASMC implementation: game_message_ique.cpp */")
        patches.setdefault(path, []).append({"before": original, "after": after})
    main_path = "src/Message2.cpp"
    for signature in ("void Message::AddChar(u8 c)", "void Message::AddChoice()", "void Message::AddCharPair()",
                      "void func_0201aca4(void)", "void func_0201b6f8(int mode)"):
        body_patch(main_path, signature)
    body_patch("src/ui/messages/_ZN7Message8LoadTextEv.cpp", "void Message::LoadText()")
    declarations = '\nextern "C" { void sm64ds_ique_add_half(unsigned); unsigned sm64ds_ique_menu_index(unsigned); extern const unsigned short sm64ds_ique_digits[10]; }\n'
    for path in (main_path, "src/Message.cpp"):
        patches.setdefault(path, []).append({"before": '#include "Message.h"', "after": '#include "Message.h"' + declarations})
    def layout(text):
        before = "        default:\n            AddChar(c);\n            added = 1;\n            data_0209d6f4 = data_0209d6f4 + 1;"
        after = """        case 0xfc:
            sm64ds_ique_add_half(0x80a2);
            added = 1;
            data_0209d6f4 = cur + 1;
            break;
        default: {
            unsigned glyph = (c << 8) | cur[1];
            sm64ds_ique_add_half(glyph * 2);
            if (glyph >= 100) sm64ds_ique_add_half(glyph * 2 + 1);
            added = 1;
            data_0209d6f4 = cur + 2;
            break;
        }"""
        if text.count(before) != 1: raise ValueError("Layout source seam differs")
        return text.replace(before, after)
    body_patch(main_path, "void Message::LayoutLine()", layout)
    def large_line(text):
        before = "        opcode = *cursor;"
        after = """        opcode = *cursor;
        if (opcode < 0xfc) {
            opcode = sm64ds_ique_menu_index((opcode << 8) | cursor[1]);
            data_0209d6f4 = cursor + 1;
        } else if (opcode == 0xfc) opcode = 0x51;"""
        if text.count(before) != 1: raise ValueError("Large-font source seam differs")
        return text.replace(before, after)
    body_patch(main_path, "void func_0201b100(int mode)", large_line)
    def titles(text):
        for before, after in [
            ("Message::AddChar(0x4d)", "sm64ds_ique_add_half(0xa2)"),
            ("Message::AddChar(0xf0)", "sm64ds_ique_add_half(0xa8)"),
            ("Message::AddChar(0xf1)", "sm64ds_ique_add_half(0xaa)"),
            ("data_0208ee74[num / 10]", "sm64ds_ique_digits[num / 10]"),
            ("data_0208ee74[num % 10]", "sm64ds_ique_digits[num % 10]"),
            ("Message::AddChar(sm64ds_ique_digits", "sm64ds_ique_add_half(sm64ds_ique_digits"),
            ("data_0208f074[0xf0]", "data_0208f074[0x54]"),
            ("data_0208f074[0x4d]", "data_0208f074[0x51]")]:
            if before not in text: raise ValueError("Pause-title source seam differs")
            text = text.replace(before, after)
        return text
    body_patch("src/Message.cpp", 'extern "C" void func_0201d850(u32 course)', titles)
    (ROOT / "android64/ilp32/message_externalize.json").write_text(json.dumps(patches, indent=2), encoding="utf-8")

    # Independent pixel-bit reference, across every half-glyph and two palettes
    # at all eight nibble offsets, unlike the game's row-expansion algorithm.
    golden = 0
    for half in range(2822):
        for style in range(2):
            ink = (15, 13)[style]
            for shift in range(8):
                output = bytearray()
                for bits in font[half * 16:half * 16 + 16]:
                    pixels = [ink if bits & (0x80 >> x) else 0 for x in range(8)]
                    pixels = pixels[-shift:] + pixels[:-shift] if shift else pixels
                    output += bytes(pixels[i] | (pixels[i + 1] << 4) for i in range(0, 8, 2))
                golden = zlib.crc32(output, golden)
    line_golden = 0
    for _, offset, _, _ in fixtures:
        for initial_shift in range(8):
            cursor, shift, output = data_start + 8 + offset, initial_shift, bytearray()
            while bank[cursor] not in (253, 255):
                high = bank[cursor]; cursor += 1
                if high == 252: halves = [(0xa2, 6)]
                else:
                    glyph = (high << 8) | bank[cursor]; cursor += 1
                    halves = [(glyph * 2, small[glyph])] if glyph < 100 else [(glyph * 2, 8), (glyph * 2 + 1, 4)]
                for half, width in halves:
                    for bits in font[half * 16:half * 16 + 16]:
                        pixels = [15 if bits & (0x80 >> x) else 0 for x in range(8)]
                        pixels = pixels[-shift:] + pixels[:-shift] if shift else pixels
                        output += bytes(pixels[i] | (pixels[i + 1] << 4) for i in range(0, 8, 2))
                    shift = (shift + width) % 8
            if len(output) > 3840: raise ValueError("Fixture exceeds original line buffer")
            line_golden = zlib.crc32(output + bytes(3840 - len(output)), line_golden)
    fixture = f"constexpr unsigned chineseBankCrc = {zlib.crc32(bank)}u;\nconstexpr unsigned glyphGoldenCrc = {golden}u;\nconstexpr unsigned lineGoldenCrc = {line_golden}u;\n"
    fixture += "struct ChineseLineFixture { unsigned message, offset, smallWidth, largeWidth; };\nstatic const ChineseLineFixture chineseLines[] = {\n"
    fixture += "\n".join("{%d,%d,%d,%d}," % row for row in fixtures) + "\n};\n"
    (BUILD / "message-fixtures.h").write_text(fixture, encoding="utf-8")
    report = {"rom_sha256": ROM_SHA256, "font_address": "0x0208f360", "font_bytes": len(font),
        "font_glyphs": 1411, "small_width_entries_used": 100, "large_width_entries": 256,
        "message_bank": "data/message/msg_data_zh.bin", "message_bytes": len(bank), "messages": count,
        "double_byte_glyphs_used": len(glyphs), "maximum_glyph": max(glyphs), "control_codes": controls,
        "source_adaptation": "Primary Message and pause-title explicit glyphs; wireless VS Message3 is not adapted or enabled.",
        "font_sha256": hashlib.sha256(font).hexdigest(), "message_sha256": hashlib.sha256(bank).hexdigest(),
        "golden_expansion_cases": 2822 * 2 * 8, "golden_crc32": golden, "line_measure_fixtures": len(fixtures),
        "original_layout_golden_cases": len(fixtures) * 8, "original_layout_golden_crc32": line_golden}
    (BUILD / "message-ique-data.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__": main()
