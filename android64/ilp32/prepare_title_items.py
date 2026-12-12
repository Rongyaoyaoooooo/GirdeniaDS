"""Validate ASMC ItemView records and adapt its removed European texture slot.

The Chinese literal pools and instruction sites below were independently
disassembled; records are checked against their actual typed consumers. No
region-wide address delta is used (several tables change order).
"""
import hashlib
import json
from pathlib import Path
import struct
import sys
from prepare_boot_data import ROOT, ROM_SHA256


def main():
    path = Path(sys.argv[1])
    raw = path.read_bytes()
    assert hashlib.sha256(raw).hexdigest() == ROM_SHA256
    sys.path.insert(0, str(ROOT.parent / "ndspy"))
    import ndspy.rom
    import ndspy.codeCompression
    rom = ndspy.rom.NintendoDSRom(raw)
    header = struct.unpack_from("<8I", rom.arm9OverlayTable, 7 * 32)
    data = ndspy.codeCompression.decompress(rom.files[header[6]])
    base = header[1]

    def word(at):
        return struct.unpack_from("<I", data, at - base)[0]

    # eu, cn, bytes, consumer schema, independently decoded literal pool slot.
    rows = [
        (0x020d75e0, 0x020e27a0, 4, "three u8 number texture S plus padding", 0x020bf4b4),
        (0x020d75e4, 0x020e27a4, 4, "three u8 number texture T plus padding", 0x020bf4b8),
        (0x020d75e8, 0x020e27b8, 8, "three u16 item texture S plus padding", 0x020c009c),
        (0x020d75f0, 0x020e27b0, 8, "three u8 number size pairs plus padding", 0x020bf4ac),
        (0x020d75f1, 0x020e27b1, 5, "height column alias in number size pairs", 0x020bf4b0),
        (0x020d75f8, 0x020e27a8, 8, "three u16 item texture T plus padding", 0x020c00a0),
        (0x020d7600, 0x020e27c8, 8, "four u16 item texture T", 0x020c00b0),
        (0x020d7608, 0x020e27c0, 8, "four u16 item texture S", 0x020c00ac),
        (0x020d7610, 0x020e27d0, 12, "ten digit widths plus padding", None),
        (0x020d761c, 0x020e27dc, 12, "three s16 number position pairs", 0x020bf4a4),
        (0x020d761e, 0x020e27de, 10, "Y column alias in number position pairs", 0x020bf4a8),
        (0x020d7628, 0x020e27e8, 16, "eight u16 item texture S", 0x020c00b4),
        (0x020d7638, 0x020e27f8, 16, "eight u16 item texture T", 0x020c00b8),
        (0x020d7648, 0x020e2808, 16, "four signed Q12 sprite depths", 0x020c0094),
        (0x020d7680, 0x020e2818, 32, "three Ov007ItemLayout rows plus padding", 0x020c00a8),
        (0x020d76a0, 0x020e2838, 32, "fifteen u8 hitbox size pairs plus padding", 0x020c0088),
        (0x020d76a1, 0x020e2839, 29, "height column alias in hitbox size pairs", 0x020c008c),
        (0x020d76c0, 0x020e2858, 40, "two Ov007HitBox records", 0x020c00a4),
        (0x020d76e8, 0x020e2880, 240, "twenty-four Ov007ItemLayout rows", 0x020c007c),
        (0x020d77d8, 0x020e2970, 288, "twenty-four Ov007ItemRow records", 0x020c0078),
        (0x020d77dc, 0x020e2974, 284, "flags column alias in item rows", None),
        (0x020d77e0, 0x020e2978, 280, "sprite mode column alias in item rows", 0x020c0084),
        (0x020d77e1, 0x020e2979, 279, "depth column alias in item rows", 0x020c0090),
        (0x020d78f8, 0x020e2a90, 300, "fifteen Ov007HitBox records", 0x020c0080),
    ]
    # Instruction-backed anchors, not merely plausible literal words.
    checks = {0x020bfd04: 0xe59f236c, 0x020bfce4: 0xe92d4ff0,
              0x020bf3b8: 0xe92d40f0, 0x020c0074: 0xe12fff1e,
              0x020bff90: 0xe3a00050, 0x020bff94: 0xe1c607b2,
              0x020c1a04: 0xe356000a, 0x020c8454: 0xe358000a,
              0x020c1c8c: 0xe3a03004, 0x020c1c9c: 0xe5c2303a,
              0x020c845c: 0xe3550000, 0x020c8460: 0x0a000004}
    for at, expected in checks.items():
        assert word(at) == expected, (hex(at), hex(word(at)))
    # Named consumer bounds: 24 items index one of 15 rectangles and 4 depths.
    for i in range(24):
        hit, flags, mode, depth, pad = struct.unpack_from("<iIBBH", data, 0x020e2970 - base + i * 12)
        assert 0 <= hit < 15 and flags & ~3 == 0 and mode == 1 and depth < 4 and pad == 0
        kind, x, y, dx, dy = struct.unpack_from("<Hhhhh", data, 0x020e2880 - base + i * 10)
        assert kind <= 10 and -512 <= x <= 512 and -512 <= y <= 512
    for i in range(15):
        unused, x0, y0, x1, y1 = struct.unpack_from("<5i", data, 0x020e2a90 - base + i * 20)
        assert unused == 0 and x0 <= x1 and y0 <= y1 and -256 <= x0 <= x1 <= 256
    assert 0x020e2970 + 24 * 12 == 0x020e2a90
    assert 0x020e2a90 + 15 * 20 == 0x020e2bbc
    records = []
    for eu, cn, size, schema, pool in rows:
        if pool:
            assert word(pool) == cn, (hex(pool), hex(cn))
        payload = data[cn - base:cn - base + size]
        records.append(dict(symbol=f"data_ov007_{eu:08x}", eu_address=eu, ique_address=cn,
                            bytes=size, schema=schema, literal_pool=pool,
                            sha256=hashlib.sha256(payload).hexdigest()))
    report = dict(rom_sha256=ROM_SHA256, records=records,
                  absent_eu_records=["data_ov007_020d7658", "data_ov007_020d766c"],
                  code_ranges=[dict(start=hex(start), end=hex(end),
                      sha256=hashlib.sha256(data[start-base:end-base]).hexdigest())
                      for start, end in [(0x020bf3b8, 0x020bf4bc), (0x020bfce4, 0x020c00bc),
                                         (0x020c19d0, 0x020c1a18), (0x020c83e8, 0x020c845c)]],
                  native_texture_slots="preserve eleven EU slots; missing language texture slot 7 is null; CN indices 7..9 map to native slots 8..10")
    build = ROOT / "android64/build/ilp32"
    (build / "title-items-validated.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    source = ROOT / "decomp/src/ui/menus/unit020b413c.cpp"
    text = source.read_text(encoding="utf-8")
    start = text.index("            t = WORK->settings->language;")
    stop = text.index("            break;\n        case 9:", start)
    reload_text = (ROOT / "decomp/src/unnamed/ov007/func_ov007_020bd1c0.c").read_text(encoding="utf-8")
    reload_start = reload_text.index("    {\n        int t = WORK->settings->language - 2;")
    reload_stop = reload_text.index("    switch (n)", reload_start)
    patches = {"src/ui/menus/unit020b413c.cpp": [
        {"before": text[start:stop], "after": "            /* ASMC has no French/Italian alternative texture. */\n"},
        {"before": "        case 7:\n            sprite->texS = 0x60;", "after": "        case 7:\n            sprite->texT = 0x50;"}],
        "src/unnamed/ov007/func_ov007_020b6a84.c": [
            {"before": "    WORK->modelReady = 0;",
             "after": "    WORK->settings->language = 4; /* ASMC's unconditional Chinese menu selector. */\n    WORK->modelReady = 0;"}],
        "src/unnamed/ov007/func_ov007_020b697c.c": [
            {"before": "        WORK->textures[i] = func_ov007_020b2308(n, i);",
             "after": "        WORK->textures[i] = i == 7 ? 0 : func_ov007_020b2308(n, i > 7 ? i - 1 : i);"}],
        "src/unnamed/ov007/func_ov007_020bd1c0.c": [
            {"before": reload_text[reload_start:reload_stop],
             "after": "    /* ASMC uses its Chinese texBank directly; no EU language overlay. */\n\n"},
            {"before": "        func_ov007_020b22e0(WORK->textures[i], h, i);",
             "after": "        if (i != 7) func_ov007_020b22e0(WORK->textures[i], h, i > 7 ? i - 1 : i);"},
            {"before": "            func_ov007_020c14b8(WORK->textures[7]);\n",
             "after": "            /* ASMC omits the European alternative texture upload. */\n"}]}
    (ROOT / "android64/ilp32/title_ique_patches.json").write_text(json.dumps(patches, indent=2), encoding="utf-8")
    print(json.dumps({"records": len(records), "native_texture_count": 10, "source_patches": sum(map(len, patches.values()))}))


if __name__ == "__main__":
    main()
