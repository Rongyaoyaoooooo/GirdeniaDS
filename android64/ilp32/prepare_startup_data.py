"""Validate missing main-module startup records and emit native relocations.

This supplements imported-data.S. It does not copy ARM executable addresses,
substitute zero for RTTI, or infer a region-wide EU/ASMC address delta.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
from compile import BUILD, NDK, ROOT, run
from prepare_boot_data import ROM_SHA256


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, required=True)
    parser.add_argument("--inventory", type=Path, default=BUILD / "full-native-compile.json")
    args = parser.parse_args()
    blob = args.rom.read_bytes()
    if hashlib.sha256(blob).hexdigest() != ROM_SHA256:
        raise ValueError("Startup data requires the validated ASMC revision")
    sys.path.insert(0, str(ROOT.parent / "ndspy"))
    import ndspy.rom
    import ndspy.codeCompression
    rom = ndspy.rom.NintendoDSRom(blob)
    data = ndspy.codeCompression.decompress(rom.arm9)
    base = rom.arm9RamAddress
    mapping = json.loads((BUILD / "ique-arm9-map-exploratory.json").read_text(encoding="utf-8"))
    if mapping["rom_sha256"] != ROM_SHA256:
        raise ValueError("Address candidate metadata belongs to another cartridge")
    mapped = {row["symbol"]: row for row in mapping["symbols"]}
    imported = json.loads((BUILD / "imported-data.json").read_text(encoding="utf-8"))
    definitions = {name for row in json.loads(args.inventory.read_text(encoding="utf-8"))["results"]
                   if row["compiled"] for name in row["defined_symbols"]}
    definitions.update(name for row in imported["accepted"] for name in row["symbols"])
    assembly, accepted, reused = [], [], []

    def read(address, size):
        if not base <= address <= base + len(data) - size:
            raise ValueError("Startup schema exceeds ARM9 initialized bytes")
        return data[address - base:address - base + size]

    def words(address, count):
        return struct.unpack("<" + "I" * count, read(address, count * 4))

    def unique(payload):
        first = data.find(payload)
        if first < 0 or data.find(payload, first + 1) >= 0:
            raise ValueError(f"Expected one independent schema match: {payload[:32]!r}")
        return base + first

    def candidate(symbol):
        row = mapped.get(symbol)
        if not row or row["conflicting"] or len(row["candidates"]) != 1:
            raise ValueError(f"No unique validated candidate for {symbol}")
        return int(row["candidates"][0]["ique_address"], 16)

    def check_candidate(symbol, address):
        if symbol in mapped and candidate(symbol) != address:
            raise ValueError(f"Source reference candidate conflicts with schema for {symbol}")

    def emit(symbol, address, size, validation, pointers=None):
        check_candidate(symbol, address)
        pointers = pointers or {}
        payload = read(address, size)
        record = {"symbol": symbol, "ique_address": hex(address), "bytes": size,
            "validation": validation, "sha256": hashlib.sha256(payload).hexdigest(),
            "native_pointer_relocations": pointers}
        if symbol in definitions:
            reused.append(record)
            return
        accepted.append(record)
        assembly.extend([f'.section .data.sm64ds_startup_{symbol},"aw",@progbits', '.p2align 2',
                         f'.global {symbol}', f'.hidden {symbol}', f'.type {symbol},%object', f'{symbol}:'])
        cursor = 0
        while cursor < size:
            if cursor in pointers:
                assembly.append('.word ' + pointers[cursor]); cursor += 4
            else:
                end = min([offset for offset in pointers if offset > cursor] + [size])
                assembly.append('.byte ' + ','.join(str(v) for v in payload[cursor:end])); cursor = end
        assembly.append(f'.size {symbol}, . - {symbol}')

    # Each diagnostic is unique; neighboring null-padded literals separately
    # establish its extent and its position in the archive metadata block.
    diagnostic = [
        ("data_0208eb9c", b"myFS_ReadFile\0", -16, b"myFS_OpenFile\0\0\0", 16, b"/ARCHIVE/ar1.narc\0"),
        ("data_0208ec74", b"myFS_OpenFileFast\0", -20, b"/ARCHIVE/ceg.narc\0", 20, b"/ARCHIVE/c2d.narc\0"),
        ("data_0208ecc4", b"myFS_OpenFileDirect\0", -20, b"/ARCHIVE/arc0.narc\0", 20, b"myFS_ConvertPathToFileID\0"),
        ("data_0208ecd8", b"myFS_ConvertPathToFileID\0", -20, b"myFS_OpenFileDirect\0", 28, bytes(8)),
    ]
    for symbol, literal, left, prefix, right, suffix in diagnostic:
        address = unique(literal)
        size = (len(literal) + 3) & ~3
        if read(address + left, len(prefix)) != prefix or read(address + right, len(suffix)) != suffix:
            raise ValueError(f"Adjacent diagnostic schema differs for {symbol}")
        if read(address + len(literal), size - len(literal)) != bytes(size - len(literal)):
            raise ValueError("Diagnostic padding differs")
        emit(symbol, address, size, "unique-source-diagnostic-and-adjacent-archive-literals")
    # "rom" occurs four times. The BOOT job's referenced instance must also
    # match this unique neighboring game-name and newline record.
    boot_names = b"ds mario\0\0\0\0rom\0\n\n\0\0"
    emit("data_0208ee5c", unique(boot_names) + 12, 4, "unique-boot-name-rom-newline-schema")
    path_separator = unique(b":/\0\0rom\0")
    emit("data_0209a044", path_separator, 4, "unique-sdk-path-separator-and-archive-name-schema")

    # The original actor hooks hold -1 when no previous scene overlay is kept.
    # Verify both actual ARM hook literal references and their compare/store
    # operations, then the independent neighbouring Chinese SDK year record.
    held_overlay = candidate("data_0208ee4c")
    if (words(0x0201a698, 1)[0] != held_overlay
        or words(0x0201a758, 1)[0] != held_overlay
        or words(0x0201a65c, 1)[0] != 0xe3e01000
        or words(0x0201a6f0, 1)[0] != 0xe3e02000
        or words(held_overlay, 1)[0] != 0xffffffff
        or read(held_overlay + 4, 8) != b"2006\0\0\0\0"):
        raise ValueError("ASMC kept-overlay sentinel and actor-hook schema differ")
    emit("data_0208ee4c", held_overlay, 4,
         "two-disassembled-actor-hook-literals-minus-one-contract-and-adjacent-year")

    # These are the original game's MSL RTTI records. The native compilation
    # disables automatic C++ RTTI, but typeinfo.cpp provides this ABI's native
    # class/si-class destructor vtables. Never point these records at Bionic TI.
    def runtime_vtable(symbol, name):
        address = candidate(symbol)
        zero, descriptor = words(address - 8, 2)
        _, name_pointer = words(descriptor, 2)
        if zero or name_pointer != unique(name.encode() + b"\0"):
            raise ValueError("Runtime typeinfo vtable header/name differs")
        if not all(base <= value < base + len(data) for value in words(address, 2)):
            raise ValueError("Runtime typeinfo destructor is outside ARM9")
        return address
    class_vtable = runtime_vtable("_ZTVN3abi17__class_type_infoE", "N3abi17__class_type_infoE")
    si_vtable = runtime_vtable("_ZTVN3abi20__si_class_type_infoE", "N3abi20__si_class_type_infoE")
    fbase, dbase, dview = [candidate(name) for name in ("_ZTI7fBase_c", "_ZTI7dBase_c", "_ZTI7dView_c")]
    if words(fbase, 2) != (class_vtable, unique(b"7fBase_c\0")):
        raise ValueError("Root actor RTTI schema differs")
    if words(dbase, 3) != (si_vtable, unique(b"7dBase_c\0"), fbase):
        raise ValueError("Actor base RTTI inheritance differs")
    if words(dview, 3) != (si_vtable, unique(b"7dView_c\0"), dbase):
        raise ValueError("View RTTI inheritance differs")
    emit("_ZTI7fBase_c", fbase, 8, "fixed-msl-class-typeinfo-schema-and-exact-name",
         {0: "_ZTVN3abi17__class_type_infoE + 8", 4: "_ZTS7fBase_c"})
    emit("_ZTI7dView_c", dview, 12, "fixed-msl-single-inheritance-schema-and-verified-base-chain",
         {0: "_ZTVN3abi20__si_class_type_infoE + 8", 4: "_ZTS7dView_c", 8: "_ZTI7dBase_c"})

    # Camera's two consecutive three-int vectors are bounded by the already
    # imported preceding vector and the independently verified dView descriptor.
    vector = candidate("data_02086eb4")
    previous = next(row for row in imported["accepted"] if "data_02086ea8" in row["symbols"])
    if int(previous["ique_address"], 16) + previous["bytes"] != vector or vector + 24 != dview:
        raise ValueError("Camera vector block is not bounded by independent records")
    emit("data_02086eb4", vector, 12, "source-three-int-vector-between-independent-adjacent-records")
    emit("data_02086ec0", vector + 12, 12, "source-three-int-vector-between-independent-adjacent-records")

    # Font blitters index these eight masks with pixel position & 7. Their
    # complete pattern is independently derived from 4bpp nibble positions.
    lower = [((1 << (4 * i)) - 1) for i in range(8)]
    upper = [(0xffffffff << (4 * i)) & 0xffffffff for i in range(8)]
    styles = [0x11111111 * (15 - 2 * i) for i in range(8)]
    masks = unique(struct.pack("<24I", *(lower + upper + styles)))
    emit("data_0208ee8c", masks, 32, "unique-complete-4bpp-mask-and-palette-schema")
    emit("data_0208eeac", masks + 32, 32, "independently-derived-eight-4bpp-upper-masks")
    emit("data_0208eecc", masks + 64, 32, "complete-eight-repeated-palette-nibble-masks")

    assembly += ['.section .note.GNU-stack,"",%progbits']
    source = BUILD / "startup-data.generated.S"
    source.write_text("\n".join(assembly) + "\n", encoding="utf-8")
    compiler = NDK / "toolchains/llvm/prebuilt/windows-x86_64/bin/clang++.exe"
    target = BUILD / "startup-data.o"
    run([compiler, "--target=aarch64-linux-android30", "-c", source, "-o", target], BUILD / "startup-data-compile.log")
    run([compiler.with_name("llvm-readelf.exe"), "-s", "-r", target], BUILD / "startup-data-elf.txt")
    manifest = {"rom_sha256": ROM_SHA256, "accepted": accepted, "reused_existing_definitions": reused,
        "source": str(source.relative_to(ROOT)), "object": str(target.relative_to(ROOT)),
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "object_sha256": hashlib.sha256(target.read_bytes()).hexdigest(),
        "rtti_contract": "Original MSL 32-bit descriptors with native game runtime vtable addresses; no Bionic RTTI or zero placeholders."}
    (BUILD / "startup-data.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({"accepted": len(accepted), "bytes": sum(row["bytes"] for row in accepted),
                      "reused": len(reused), "object": manifest["object"]}, indent=2))


if __name__ == "__main__":
    main()
