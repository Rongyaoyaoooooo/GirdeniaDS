"""Build a standalone native engine ABI probe; does not access a USB device."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import struct

from compile import BUILD, NDK, ROOT, run


def audit_elf(binary):
    data = binary.read_bytes()
    if data[:6] != b"\x7fELF\x02\x01" or struct.unpack_from("<HH", data, 16) != (2, 183):
        raise RuntimeError("Expected a statically located ELF64 AArch64 executable")
    phoff, shoff = struct.unpack_from("<QQ", data, 32)
    phsize, phcount, shsize, shcount, strindex = struct.unpack_from("<HHHHH", data, 54)
    loads = []
    for index in range(phcount):
        kind, flags, offset, address, physical, filesz, memsz, alignment = struct.unpack_from(
            "<IIQQQQQQ", data, phoff + index * phsize)
        if kind == 1:
            if address < 0x10000000 or address + memsz >= 0x20000000:
                raise RuntimeError("Native image is outside the reserved low-address range")
            loads.append({"address": hex(address), "bytes": memsz, "flags": flags})
    headers = [struct.unpack_from("<IIQQQQIIQQ", data, shoff + i * shsize) for i in range(shcount)]
    names = data[headers[strindex][4]:headers[strindex][4] + headers[strindex][5]]
    sections = {names[h[0]:].split(b"\0", 1)[0].decode(): h for h in headers}
    initializers = sections["sm64ds_init32"]
    if initializers[5] != 4 or ".ctors" in sections or ".dtors" in sections:
        raise RuntimeError("Expected one explicitly managed 32-bit game initializer")
    constructor = struct.unpack_from("<I", data, initializers[4])[0]
    if not any(row["flags"] & 1 and int(row["address"], 16) <= constructor
               < int(row["address"], 16) + row["bytes"] for row in loads):
        raise RuntimeError("Game initializer does not point to native executable code")
    return {"load_segments": loads, "game_initializer_bytes": 4,
            "game_initializer_address": hex(constructor)}


def main():
    sources = ["android64/ilp32/core_probe.cpp", "decomp/src/ApproachAngle.cpp",
               "decomp/src/runtime/graphics/fader/d_fader.cpp"]
    report = BUILD / "core-compile.json"
    subprocess.run([sys.executable, str(ROOT / "android64/ilp32/compile.py"),
                    *sources, "--runtime", "native", "--report", str(report)], cwd=ROOT, check=True)
    objects = [ROOT / row["object"] for row in json.loads(report.read_text())["results"]]
    clang = NDK / "toolchains/llvm/prebuilt/windows-x86_64/bin/clang++.exe"
    binary = BUILD / "sm64ds-native-core-probe"
    run([clang, "--target=aarch64-linux-android30", "-std=c++17", "-O2", "-static",
         "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections",
         "-Wl,--image-base=0x10000000", "-Wl,-z,max-page-size=16384",
         "-Wl,-T,android64/ilp32/init32.ld", "-Wl,-Map,android64/build/ilp32/core.map",
         ROOT / "android64/ilp32/core_host.cpp", ROOT / "android64/ilp32/low_stack.S",
         *objects, "-o", binary], BUILD / "core-link.log")
    readelf = clang.with_name("llvm-readelf.exe")
    run([readelf, "-h", "-S", "-l", binary], BUILD / "core-elf.txt")
    audit = audit_elf(binary)
    inputs = [*sources, "android64/ilp32/core_host.cpp", "android64/ilp32/low_stack.S",
              "android64/ilp32/init32.ld", "android64/ilp32/compile.py",
              "android64/ilp32/guest_symbols.py",
              "android64/ilp32/data_aliases.py", "android64/ilp32/source_layout.py",
              "android64/ilp32/mmio_ir.py",
              "android64/ilp32/compatibility.py", "android64/ilp32/build_core.py"]
    manifest = {"binary": str(binary.relative_to(ROOT)),
                "sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
                "instruction_set": "AArch64", "elf_class": "ELF64", "game_pointer_bytes": 4,
                "image_base": "0x10000000", "game_stack_base": "0x20000000",
                "game_heap_base": "0x30000000", "device_test": "pending", "elf_audit": audit,
                "inputs": {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in inputs}}
    (BUILD / "core-build.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Built and audited {binary.name}: {manifest['sha256']} (device test pending)")


if __name__ == "__main__":
    main()
