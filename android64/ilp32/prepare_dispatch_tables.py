"""Validate the voice-count scalar and the adjacent particle function tables.

Pointer identities are checked against an independently mapped quad function,
the original relocation order, contiguous function boundaries, instruction
forms and geometric constants. No ARM code or ARM pointer is used at runtime.
"""
import hashlib
import json
import struct
import sys
from pathlib import Path
from prepare_boot_data import ROOT, ROM_SHA256


def main():
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    blob = parser.parse_args().rom.read_bytes()
    if hashlib.sha256(blob).hexdigest() != ROM_SHA256: raise ValueError("Wrong cartridge")
    sys.path.insert(0, str(ROOT.parent / "ndspy"))
    import ndspy.rom
    import ndspy.codeCompression
    rom = ndspy.rom.NintendoDSRom(blob)
    data = ndspy.codeCompression.decompress(rom.arm9)
    base = rom.arm9RamAddress
    build = ROOT / "android64/build/ilp32"
    rows = json.loads((build / "ique-arm9-map-exploratory.json").read_text())["symbols"]
    def anchor(name, count):
        row = next(row for row in rows if row["symbol"] == name)
        if row["conflicting"] or len(row["candidates"]) != 1 or len(row["candidates"][0]["evidence"]) < count:
            raise ValueError(f"Unconfirmed independent anchor {name}")
        return int(row["candidates"][0]["ique_address"], 16)
    def words(address, count):
        if not base <= address <= base + len(data) - count * 4:
            raise ValueError("Function/data span outside ARM9")
        return struct.unpack_from(f"<{count}I", data, address - base)
    table = anchor("data_02099fb0", 3)
    end = anchor("data_02099fc4", 1)
    xy = anchor("func_0204c24c", 4)
    if end - table != 20: raise ValueError("Adjacent data boundaries disagree")
    scalar, pointer_xy, pointer_xz, pointer_y, pointer_xyz = words(table, 5)
    xz, xyz, y = xy - 0xb8, xy - 0xb8 - 0xac, xy - 0xb8 - 0xac - 0x40
    if scalar != 4 or (pointer_xy, pointer_xz, pointer_y, pointer_xyz) != (xy, xz, y, xyz):
        raise ValueError("Voice scalar or original four-function relocation order disagrees")
    # Direct stores in the source's twelve-cell Y rotation, preserving sine,
    # cosine and zero signs. These forms contain no relocatable instructions.
    expected_y = (0xe5821000, 0xe3a0c000, 0xe582c00c, 0xe5820018, 0xe582c024, 0xe582c004,
                  0xe3a03a01, 0xe5823010, 0xe582c01c, 0xe582c028, 0xe2600000, 0xe5820008,
                  0xe582c014, 0xe5821020, 0xe582c02c, 0xe12fff1e)
    if words(y, 16) != expected_y: raise ValueError("Y-rotation register/store schema disagrees")
    xyz_words = words(xyz, 43)
    # The diagonal rotation uses exact source Q12 constants 1/3 and sqrt(1/3),
    # then stores diag/plus/minus/zero in the twelve source matrix cells.
    expected_xyz_stores = (0xe5821000, 0xe083c005, 0xe582c00c, 0xe0430005, 0xe5820018,
                           0xe5824024, 0xe5820004, 0xe5821010, 0xe582c01c, 0xe5824028,
                           0xe582c008, 0xe5820014, 0xe5821020, 0xe582402c)
    if xyz_words[24:38] != expected_xyz_stores or xyz_words[-5:] != (0xe28dd004, 0xe8bd43f0, 0xe12fff1e, 0x555, 0x93d):
        raise ValueError("Diagonal-rotation Q12 constants/store schema disagrees")
    # Both quad functions share instructions; only VTX10 coordinates differ.
    quad_code = (0xe92d4000, 0xe24dd004, 0xe3a02a01, 0xe1a00012, 0xe1a01112, 0xe1a00400,
                 0xe1a00840, 0xe1a01401, 0xe1a00800, 0xe1a01841, 0xe1a01801, 0xe1a02821,
                 0xe1a01820, 0xe59f005c, 0xe3a03001, 0xe59fc058, 0xe5803000, 0xe3a0e000,
                 0xe59f0050, 0xe59f3050, 0xe58ce000, 0xe5830000, 0xe59f0048, 0xe58c1000,
                 0xe5830000, 0xe1811802, 0xe59f003c, 0xe58c1000, 0xe5830000, 0xe1a00802,
                 0xe59f1030, 0xe58c0000, 0xe59f002c, 0xe5831000, 0xe580e000, 0xe28dd004,
                 0xe8bd4000, 0xe12fff1e)
    def vertex(x, y, z): return ((x >> 6) & 1023) | (((y >> 6) & 1023) << 10) | (((z >> 6) & 1023) << 20)
    for address, plane in ((xy, "xy"), (xz, "xz")):
        raw = words(address, 46)
        points = [(-4096, 4096), (4096, 4096), (4096, -4096), (-4096, -4096)]
        vertices = [vertex(x, h, 0) if plane == "xy" else vertex(x, 0, h) for x, h in points]
        expected_pool = (0x04000500, 0x04000488, vertices[0], 0x04000490, *vertices[1:], 0x04000504)
        if raw[:38] != quad_code or raw[38:] != expected_pool:
            raise ValueError(f"{plane} textured quad instruction/vertex schema disagrees")
    report = {"rom_sha256": ROM_SHA256, "ique_address": hex(table), "bytes": 20,
              "slot9_voice_count": scalar, "source_relocations": {
                  "data_02099fb4": ["func_0204c24c", "func_0204c194"],
                  "data_02099fbc": ["func_0204c0a8", "func_0204c0e8"]},
              "validated_pointer_targets": [hex(value) for value in words(table + 4, 4)],
              "validation": ["independent data boundaries", "four-callsite XY function anchor",
                             "Y rotation instructions", "XYZ matrix stores and Q12 constants",
                             "quad code and independently packed geometric vertices"],
              "sha256": hashlib.sha256(data[table-base:end-base]).hexdigest()}
    (build / "particle-dispatch-data.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (build / "particle-dispatch-validated.h").write_text(
        "// Generated only after the actual ASMC tables and target schemas pass.\n"
        f"static constexpr unsigned validatedSlot9VoiceCount = {scalar};\n", encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__": main()
