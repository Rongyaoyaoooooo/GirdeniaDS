"""Import ASMC overlay 1 sprite templates and shadow models by their schemas.

OAM lists are walked to their own terminator, then every pointer-table edge is
checked against the reconstructed list boundary. Shadow models are identified by
their literal material/bone names and followed through their typed pointer fields.
No overlay-wide regional offset is used. Cartridge code and RTTI are not imported.
"""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
from prepare_boot_data import ROOT, ROM_SHA256


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    args = parser.parse_args()
    blob = args.rom.read_bytes()
    if hashlib.sha256(blob).hexdigest() != ROM_SHA256:
        raise ValueError("Wrong cartridge revision")
    sys.path.insert(0, str(ROOT.parent / "ndspy"))
    import ndspy.rom
    import ndspy.codeCompression
    rom = ndspy.rom.NintendoDSRom(blob)
    info = struct.unpack_from("<8I", rom.arm9OverlayTable, 32)
    base, image_size, bss_size = info[1:4]
    data = ndspy.codeCompression.decompress(rom.files[info[6]])
    if len(data) != image_size or bss_size != 0x40:
        raise ValueError("Overlay 1 layout changed")
    config = ROOT / "decomp/config/arm9/overlays/ov001"
    symbols = defaultdict(list)
    for line in (config / "symbols.txt").read_text().splitlines():
        match = re.match(r"(\S+) kind:(?:data|bss).* addr:(0x[0-9a-f]+)", line)
        if match:
            symbols[int(match[2], 16)].append(match[1])
    ordered = sorted(symbols)
    sizes = {address: ordered[i + 1] - address for i, address in enumerate(ordered[:-1])}
    relocs = {}
    for line in (config / "relocs.txt").read_text().splitlines():
        match = re.match(r"from:(0x[0-9a-f]+) kind:load to:(0x[0-9a-f]+) module:overlay\(1\)", line)
        if match:
            relocs[int(match[1], 16)] = int(match[2], 16)

    def payload(address, size):
        if address < base or size < 0 or address + size > base + len(data):
            raise ValueError("Payload escapes overlay image")
        return data[address - base:address - base + size]

    def u32(address):
        return struct.unpack("<I", payload(address, 4))[0]

    def unique_string(text):
        encoded = text.encode("ascii") + b"\0"
        if data.count(encoded) != 1:
            raise ValueError("Non-unique data anchor " + text)
        return base + data.index(encoded)

    rows, mapped = {}, {}

    def add(eu, chinese, size, rule):
        raw = payload(chinese, size)
        if eu in rows and (rows[eu]["ique_address"] != chinese or rows[eu]["bytes"] != size):
            raise ValueError("Conflicting structural mapping")
        mapped[eu] = chinese
        rows[eu] = {"eu_address": eu, "ique_address": chinese, "bytes": size, "symbols": symbols[eu],
                    "rule": rule, "sha256": hashlib.sha256(raw).hexdigest()}

    # Exact RTTI name plus its preceding pointer gives the OAM region's upper
    # boundary independently of the list walker. No native RTTI data are copied.
    cap_name = unique_string("10dCapIcon_c")
    oam_end = cap_name - 8
    if u32(oam_end + 4) != cap_name:
        raise ValueError("RTTI pointer does not delimit sprite data")
    cursor = (info[5] + 31) & ~31
    oam_begin = cursor
    removed = 0x020abda8
    localized = {0x020abbb4, 0x020abbf4, 0x020abdd8, 0x020abf20, 0x020ac078}
    for eu in (a for a in ordered if 0x020ab800 <= a < 0x020ad450 and a != removed):
        start = cursor
        if eu in relocs:
            # ASMC's language-5 table has three entries. EU's fourth points at
            # a removed, unreferenced sprite; native callers use indices 0..2.
            count = 3 if eu == 0x020abd98 else sizes[eu] // 4
            for offset in range(0, count * 4, 4):
                if eu + offset not in relocs or not base <= u32(cursor + offset) < base + len(data):
                    raise ValueError("OAM table contains an unrecognized pointer")
            cursor += count * 4
            rule = "oam-pointer-table-edges"
        else:
            for _ in range(64):
                attr = struct.unpack("<4H", payload(cursor, 8))
                if attr[0] >> 14 == 3:
                    raise ValueError("Reserved OBJ shape in sprite template")
                cursor += 8
                if attr[3] == 0xffff:
                    break
            else:
                raise ValueError("OAM template has no bounded terminator")
            if eu not in localized and cursor - start != sizes[eu]:
                raise ValueError(f"Unexpected sprite record count at {eu:#x}")
            rule = "oam-terminated-records-and-adjacent-boundaries"
        add(eu, start, cursor - start, rule)
    if cursor != oam_end:
        raise ValueError("OAM walker does not reach the independent RTTI boundary")

    # Shadow models: find the real BMD header by its one-bone/one-material
    # schema and the bone's exact name, then follow every typed pointer.
    mat_name = unique_string("mat_shadow")
    cube_name = unique_string("shadow_cube")
    cylinder_name = unique_string("shadow_cylinder")
    for eu, cn, size in ((0x020ad49c, mat_name, 12), (0x020ad4a8, cube_name, 12),
                         (0x020ad4b4, cylinder_name, 16)):
        add(eu, cn, size, "unique-shadow-name")
    bss_map = {0x020ad640: base + image_size + 0x20, 0x020ad644: base + image_size + 0x24}
    mapped.update(bss_map)
    shadow_schemas = [
        (cube_name, 0x020ad524, 0x020ad59c, 0x020ad4f4, 0x020ab618, 0x020ab620,
         0x020ab604, 0x020ab5fc, 0x020ab5f8, 0x020ab640, 0x70, 0x020ad644),
        (cylinder_name, 0x020ad560, 0x020ad5dc, 0x020ad4c4, 0x020ab610, 0x020ab630,
         0x020ab600, 0x020ab608, 0x020ab60c, 0x020ab6b0, 0x134, 0x020ad640),
    ]
    for name, bmd_eu, bone_eu, mat_eu, lists_eu, header_eu, trans_eu, mids_eu, dids_eu, geom_eu, geom_size, bss_eu in shadow_schemas:
        candidates = []
        for cn in range(base, base + len(data) - 60, 4):
            values = struct.unpack("<15I", payload(cn, 60))
            if values[0] or values[1] != 1 or values[3] != 1 or any(values[5:9]) or values[9] != 1:
                continue
            bone = values[2]
            if not base <= bone <= base + len(data) - 64 or u32(bone + 4) != name:
                continue
            candidates.append((cn, values))
        if len(candidates) != 1:
            raise ValueError("Shadow BMD schema is not unique")
        bmd, words = candidates[0]
        bone, lists, material = words[2], words[4], words[10]
        if words[11] != bss_map[bss_eu] or any(words[12:]) or u32(bone) != 0:
            raise ValueError("Shadow BMD transform or bone schema differs")
        if tuple(u32(bone + offset) for offset in (0x10, 0x14, 0x18)) != (0x1000,) * 3 or u32(bone + 0x30) != 1:
            raise ValueError("Shadow bone scale or material count differs")
        if u32(material) != mat_name or tuple(u32(material + offset) for offset in (4, 8, 12, 16, 0x24)) != (0xffffffff, 0xffffffff, 0x1000, 0x1000, 0x001f0080):
            raise ValueError("Shadow material schema differs")
        if u32(lists) != 1:
            raise ValueError("Shadow display-list count differs")
        header = u32(lists + 4)
        if u32(header) != 1 or u32(header + 8) != geom_size:
            raise ValueError("Shadow geometry descriptor differs")
        trans, geometry = u32(header + 4), u32(header + 12)
        material_ids, display_ids = u32(bone + 0x34), u32(bone + 0x38)
        if u32(trans) or u32(material_ids) or u32(display_ids):
            raise ValueError("Single-bone shadow must address matrix/material/display-list zero")
        for eu, cn, size, kind in (
            (bmd_eu, bmd, 60, "shadow-bmd"), (bone_eu, bone, sizes[bone_eu], "shadow-bone"),
            (mat_eu, material, 48, "shadow-material"), (lists_eu, lists, 8, "shadow-list-array"),
            (header_eu, header, 16, "shadow-list-descriptor"), (trans_eu, trans, 4, "shadow-transform-id"),
            (mids_eu, material_ids, 4, "shadow-material-id"), (dids_eu, display_ids, 4, "shadow-list-id"),
            (geom_eu, geometry, geom_size, "bounded-shadow-geometry")):
            add(eu, cn, size, kind)

    # Every imported pointer must be an exact edge in the reconstructed graph.
    # Emit native relocations only after all targets have been independently
    # established by record boundaries, names, or BMD field schemas.
    pointer_count = 0
    for eu, row in rows.items():
        row["relocations"] = []
        for position in range(0, row["bytes"], 4):
            if eu + position not in relocs:
                continue
            target = relocs[eu + position]
            if target not in mapped or u32(row["ique_address"] + position) != mapped[target]:
                raise ValueError(f"Pointer mapping disagrees at {eu + position:#x}")
            row["relocations"].append({"offset": position, "target_eu": target,
                                        "target_symbol": symbols[target][0]})
            pointer_count += 1

    # Pack individually validated records. Keep the relocated initial image as
    # a separate read-only template for every actual load of module 1.
    offset = 0
    for eu in sorted(rows):
        rows[eu]["native_offset"] = offset
        offset += rows[eu]["bytes"]
    assembly = []
    for initial in (False, True):
        section = '.rodata.sm64ds_ov001_initial,"a"' if initial else '.data.sm64ds_ov001_data,"aw"'
        root = "sm64ds_ov001_initial" if initial else "sm64ds_ov001_data"
        assembly += [".section " + section + ",%progbits", ".balign 4", f".global {root}", f".hidden {root}", root + ":"]
        for eu in sorted(rows):
            row = rows[eu]
            if not initial:
                for name in row["symbols"]:
                    assembly += [f".global {name}", f".hidden {name}", name + ":"]
            fixes = {r["offset"]: r["target_symbol"] for r in row["relocations"]}
            for position in range(0, row["bytes"], 4):
                value = fixes.get(position, hex(u32(row["ique_address"] + position)))
                assembly.append(".word " + value)
        assembly += [f".global {root}_end", f".hidden {root}_end", root + "_end:"]
    assembly += ['.section .rodata.sm64ds_ov001_size,"a",%progbits', '.balign 4',
                 '.global sm64ds_ov001_image_bytes', '.hidden sm64ds_ov001_image_bytes',
                 'sm64ds_ov001_image_bytes:', '.word ' + str(offset),
                 '.section .note.GNU-stack,"",%progbits']
    build = ROOT / "android64/build/ilp32"
    (build / "overlay1-data.S").write_text("\n".join(assembly) + "\n", encoding="utf-8")
    report = {"rom_sha256": ROM_SHA256, "overlay_id": 1, "oam_begin": oam_begin, "oam_end": oam_end,
              "total_bytes": offset, "pointer_relocations": pointer_count, "entries": list(rows.values()),
              "unmapped_eu_removed_symbol": {"symbol": symbols[removed][0], "eu_address": removed,
                  "reason": "ASMC language-5 table has three pointers; unused fourth EU sprite absent"},
              "native_bss_targets": [{"symbol": symbols[eu][0], "ique_address": cn} for eu, cn in bss_map.items()]}
    (build / "overlay1-data.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"records": len(rows), "bytes": offset, "relocations": pointer_count,
                      "oam_boundaries": [hex(oam_begin), hex(oam_end)]}))


if __name__ == "__main__":
    main()
