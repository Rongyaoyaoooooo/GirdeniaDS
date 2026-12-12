"""Validate ASMC overlay metadata for native module activation.

This writes metadata and absolute overlay IDs, never executable cartridge code.
Only modules 0 and 1 currently have an implemented activation/reset contract.
Missing overlay data remain undefined linker symbols, rather than raw DS pointers.
"""
import argparse
import hashlib
import json
import re
import struct
import sys
import zlib
from pathlib import Path
from prepare_boot_data import ROOT, ROM_SHA256


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    args = parser.parse_args()
    blob = args.rom.read_bytes()
    if hashlib.sha256(blob).hexdigest() != ROM_SHA256:
        raise ValueError("Overlay catalog requires the validated ASMC revision 0 ROM")
    sys.path.insert(0, str(ROOT.parent / "ndspy"))
    import ndspy.rom
    import ndspy.codeCompression
    rom = ndspy.rom.NintendoDSRom(blob)
    table = rom.arm9OverlayTable
    if not table or len(table) % 32:
        raise ValueError("Invalid ARM9 overlay table")
    rows = []
    for position in range(0, len(table), 32):
        words = struct.unpack_from("<8I", table, position)
        oid, base, size, bss, begin, end, file_id, packed = words
        if oid != position // 32 or file_id >= len(rom.files):
            raise ValueError("Invalid overlay identity or FAT reference")
        if not (0x02000000 <= base <= base + size + bss <= 0x02400000):
            raise ValueError("Overlay lies outside main memory")
        if not (base <= begin <= end <= base + size) or (end - begin) % 4:
            raise ValueError("Invalid overlay constructor range")
        stored = rom.files[file_id]
        if packed >> 24 & 1 and packed & 0xffffff != len(stored):
            raise ValueError("Compressed overlay length disagrees with FAT")
        expanded = ndspy.codeCompression.decompress(stored)
        if len(expanded) != size:
            raise ValueError("Overlay expanded size disagrees with metadata")
        ctors = expanded[begin - base:end - base]
        if oid in (0, 1, 7) and any(ctors):
            raise ValueError("Native bootstrap modules unexpectedly need cartridge constructors")
        rows.append({"id": oid, "metadata": words, "stored_bytes": len(stored),
                     "crc32": zlib.crc32(stored), "sha256": hashlib.sha256(stored).hexdigest(),
                     "nonzero_constructors": sum(bool(x[0]) for x in struct.iter_unpack("<I", ctors)),
                     "activation_implemented": oid in (0, 1, 7)})
    # The two native modules have no dynamic C++ initialization, and the original
    # overlay 0 source contains the complete private asset-path table.
    for oid in (0, 1, 7):
        config = ROOT / f"decomp/config/arm9/overlays/ov{oid:03}/delinks.txt"
        match = re.search(r"\.ctor\s+start:(0x[0-9a-f]+) end:(0x[0-9a-f]+)", config.read_text())
        if not match or int(match[1], 16) != int(match[2], 16):
            raise ValueError("Bootstrap source constructor contract changed")
    build = ROOT / "android64/build/ilp32"
    build.mkdir(parents=True, exist_ok=True)
    entries = []
    for row in rows:
        words = ",".join(hex(word) + "u" for word in row["metadata"])
        entries.append("{{%s},%du,0x%08xu}" % (words, row["stored_bytes"], row["crc32"]))
    (build / "overlay-catalog.h").write_text(
        "// Generated from the locally validated ASMC ROM. Private build output.\n"
        "struct OverlayCatalogEntry { std::uint32_t metadata[8], storedBytes, crc32; };\n"
        "static constexpr OverlayCatalogEntry overlayCatalog[] = {\n" + ",\n".join(entries) + "\n};\n",
        encoding="utf-8")
    assembly = []
    for row in rows:
        name = "OVERLAY_%d_ID" % row["id"]
        assembly += [f".global {name}", f".hidden {name}", f".set {name}, {row['id']}"]
    (build / "overlay-ids.S").write_text("\n".join(assembly) + '\n.section .note.GNU-stack,"",%progbits\n', encoding="utf-8")
    report = {"rom_sha256": ROM_SHA256, "rows": rows,
              "supported_modules": [0, 1, 7], "title_module_7_ready": True,
              "module_0": "source-native asset path table; no mutable state or constructors",
              "module_1": "native CapIconMgr state reset and source vtables; prepare_overlay1_data.py supplies validated OAM/shadow data"}
    (build / "overlay-catalog.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"overlays": len(rows), "supported_modules": [0, 1, 7], "title_module_7_ready": True}))


if __name__ == "__main__":
    main()
