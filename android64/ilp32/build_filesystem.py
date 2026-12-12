"""Build original NitroFS/asset initializer against native read-only ROM I/O."""
import argparse
import csv
import hashlib
import json
import subprocess
import sys
import zlib
from pathlib import Path
from compile import BUILD, NDK, ROOT, run
from prepare_boot_data import ROM_SHA256
from prepare_archive_data import prepare


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rom", type=Path, required=True)
    args = parser.parse_args()
    rom = args.rom.read_bytes()
    if hashlib.sha256(rom).hexdigest() != ROM_SHA256:
        raise ValueError("Use the validated ASMC cartridge")
    prepare(args.rom)
    with (BUILD / "engine-handles.tsv").open(encoding="utf-8", newline="") as stream:
        engine = list(csv.DictReader(stream, delimiter="\t"))
    with (BUILD / "native-assets.tsv").open(encoding="utf-8", newline="") as stream:
        next(stream)
        assets = {int(row["handle"]): row for row in csv.DictReader(stream, delimiter="\t")}
    archives = json.loads((BUILD / "native-assets.json").read_text(encoding="utf-8"))["archives"]
    fixture = ["struct ExpectedFile { unsigned id, bytes, crc; const char *path; unsigned decodedBytes, decodedCrc; };",
               "static const ExpectedFile expectedFiles[] = {"]
    for index, row in enumerate(engine):
        asset = assets[index]
        if row["path"] != asset["path"]:
            raise ValueError("Engine path index differs")
        size, offset = int(asset["stored_bytes"]), int(asset["rom_offset"])
        fixture.append('{%s,%s,%s,%s,%s,%s},' % (row["file_id"], size, zlib.crc32(rom[offset:offset + size]), json.dumps(row["path"]), asset["decoded_bytes"], asset["crc32"]))
    fixture += ["};", "struct ExpectedMember { unsigned bytes, crc, decodedBytes, decodedCrc; };",
                "static const ExpectedMember expectedMembers[] = {"]
    for archive in archives:
        for handle in range(archive["first_handle"], archive["end_handle"]):
            asset = assets[handle]
            size, offset = int(asset["stored_bytes"]), int(asset["rom_offset"])
            fixture.append('{%s,%s,%s,%s},' % (size, zlib.crc32(rom[offset:offset + size]), asset["decoded_bytes"], asset["crc32"]))
    fixture += ["};", "struct ExpectedArchive { const char *name, *path; unsigned first, members; };",
                "static const ExpectedArchive expectedArchives[] = {"]
    first = 0
    for archive in archives:
        fixture.append('{%s,%s,%s,%s},' % (json.dumps(archive["name"]), json.dumps(archive["path"]), first, archive["members"]))
        first += archive["members"]
    fixture += ["};"]
    (BUILD / "filesystem-fixtures.h").write_text("\n".join(fixture) + "\n", encoding="utf-8")
    sources = ["android64/ilp32/filesystem_probe.cpp", "android64/ilp32/game_filesystem.cpp",
        "android64/ilp32/game_archive_data.cpp", "android64/ilp32/font_storage.cpp",
        "android64/ilp32/memory_math.cpp", "android64/ilp32/heap_storage.cpp",
        "decomp/src/engine/os/OS_Thread.cpp", "decomp/src/engine/os/OS_Mutex.cpp",
        "decomp/src/engine/heap/Heap.cpp", "decomp/src/engine/heap/ExpandingHeapAllocator.cpp",
        "decomp/src/engine/heap/SolidHeapAllocator.cpp", "decomp/src/engine/heap/NestedHeapIterator.cpp",
        "decomp/src/engine/fs/FS_File.c", "decomp/src/engine/fs/FS_Archive.cpp",
        "decomp/src/engine/fs/FS_Command.cpp", "decomp/src/engine/fs/FS_CommandDefault.cpp",
        "decomp/src/FSi_AppendToList.c", "decomp/src/FSi_CutFromList.c",
        "decomp/src/runtime/filesystem/InitializeAssetHandleTable.c",
        "decomp/src/AllocAssetHandleTable.cpp", "decomp/src/SetAssetHandleFileID.c",
        "decomp/src/unnamed/arm9/0201/func_020189f0.c", "decomp/src/myFS_ReadFile.c",
        "decomp/src/engine/sound/SoundEngine.cpp", "decomp/src/cstd6.cpp", "decomp/src/cstd4.cpp",
        "decomp/src/SharedFilePtr.cpp", "decomp/src/LoadFile.c", "decomp/src/LoadFileAt.c",
        "decomp/src/LoadArchive.c", "decomp/src/UnloadArchive.c", "decomp/src/UnloadArchives.c",
        "decomp/src/LoadFont.cpp", "decomp/src/Deallocate.cpp", "decomp/src/engine/gx/GX_BgCnt.c"]
    sources += ["decomp/src/unnamed/arm9/0201/" + name for name in (
        "func_0201818c.cpp", "func_0201817c.c", "func_02018270.c", "func_0201834c.cpp", "func_020184e0.cpp",
        "func_02018568.c", "func_02018598.c", "func_020185c0.c", "func_020186c0.c", "func_02018770.c",
        "func_02018908.cpp", "func_02018934.cpp", "func_02018a24.c", "func_02018ac4.c")]
    report = BUILD / "filesystem-compile.json"
    subprocess.run([sys.executable, str(ROOT / "android64/ilp32/compile.py"),
                    *sources, "--report", str(report)], cwd=ROOT, check=True)
    rows = json.loads(report.read_text(encoding="utf-8"))["results"]
    clang = NDK / "toolchains/llvm/prebuilt/windows-x86_64/bin/clang++.exe"
    native = ["filesystem_host.cpp", "native_filesystem.cpp", "native_context.cpp", "native_context.S", "low_stack.S",
              "native_cache.cpp", "native_palette.cpp"]
    binary = BUILD / "sm64ds-native-filesystem-probe"
    run([clang, "--target=aarch64-linux-android30", "-std=c++17", "-O2", "-static",
         "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections",
         "-Wl,--image-base=0x10000000", "-Wl,-z,max-page-size=16384",
         *[ROOT / "android64/ilp32" / name for name in native],
         *[ROOT / row["object"] for row in rows], "-o", binary], BUILD / "filesystem-link.log")
    inputs = [*sources, *["android64/ilp32/" + name for name in native],
        *["android64/ilp32/" + name for name in ("build_filesystem.py", "compile.py", "compatibility.py", "guest_symbols.py", "data_aliases.py", "source_layout.py", "mmio_ir.py")],
        "android64/build/ilp32/filesystem-fixtures.h", "android64/build/ilp32/archive-data.generated.h",
        "android64/build/ilp32/font-expected.h", "android64/ilp32/prepare_archive_data.py"]
    manifest = {"binary": str(binary.relative_to(ROOT)), "sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
        "rom_sha256": ROM_SHA256, "original_asset_count": len(engine), "narc_members": first,
        "watchdog": "test-only interaction observer; timer not under test",
        "inputs": {source: hashlib.sha256((ROOT / source).read_bytes()).hexdigest() for source in inputs}}
    (BUILD / "filesystem-build.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in manifest.items() if key != "inputs"}, indent=2))


if __name__ == "__main__":
    main()
