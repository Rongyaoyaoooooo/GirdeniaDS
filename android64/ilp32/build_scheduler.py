"""Build the original SDK scheduler against the native AArch64 context HAL."""
import hashlib
import json
import subprocess
import sys
from compile import BUILD, NDK, ROOT, run


def main():
    fixture_root = ROOT / "android64/build/ique-boot"
    fixture_source = BUILD / "boot-fixtures.cpp"
    arrays, rows_fixture = [], []
    for index, symbol in enumerate(("data_02091570", "data_020916d8", "data_020918c4")):
        for suffix in ("bin", "raw"):
            data = (fixture_root / (symbol + "." + suffix)).read_bytes()
            arrays.append("static const unsigned char boot_%d_%s[] = {%s};" %
                          (index, suffix, ",".join(str(byte) for byte in data)))
        rows_fixture.append("{boot_%d_bin, boot_%d_raw, sizeof(boot_%d_raw)}" % (index, index, index))
    fixture_source.write_text("\n".join(arrays) + '\nextern "C" {\n'
                             'struct BootFixture { const unsigned char *compressed, *expanded; unsigned bytes; };\n'
                             'extern const BootFixture sm64ds_boot_fixtures[3] = {'
                             + ",".join(rows_fixture) + '};\n}\n', encoding="utf-8")
    sources = ["android64/ilp32/scheduler_probe.cpp", "android64/ilp32/memory_math.cpp",
               "decomp/src/engine/os/OS_Thread.cpp", "decomp/src/engine/os/OS_Mutex.cpp",
               "android64/ilp32/heap_storage.cpp", "decomp/src/engine/heap/Heap.cpp",
               "decomp/src/engine/heap/ExpandingHeapAllocator.cpp",
               "decomp/src/engine/heap/SolidHeapAllocator.cpp", "decomp/src/engine/heap/NestedHeapIterator.cpp",
               "decomp/src/unnamed/arm9/0201/func_0201a244.cpp",
               "decomp/src/unnamed/arm9/0201/func_0201a1bc.cpp", str(fixture_source.relative_to(ROOT))]
    sources += ["android64/ilp32/game_asset_io.cpp", "android64/ilp32/font_storage.cpp",
                "decomp/src/LoadFont.cpp", "decomp/src/Deallocate.cpp", "decomp/src/engine/gx/GX_BgCnt.c"]
    report = BUILD / "scheduler-compile.json"
    subprocess.run([sys.executable, str(ROOT / "android64/ilp32/compile.py"),
                    *sources, "--report", str(report)], cwd=ROOT, check=True)
    rows = json.loads(report.read_text(encoding="utf-8"))["results"]
    clang = NDK / "toolchains/llvm/prebuilt/windows-x86_64/bin/clang++.exe"
    native_sources = ["scheduler_host.cpp", "native_context.cpp", "native_context.S", "low_stack.S",
                      "native_asset_io.cpp", "native_palette.cpp"]
    binary = BUILD / "sm64ds-native-scheduler-probe"
    run([clang, "--target=aarch64-linux-android30", "-std=c++17", "-O2", "-static",
         "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections",
         "-Wl,--image-base=0x10000000", "-Wl,-z,max-page-size=16384",
         *[ROOT / "android64/ilp32" / name for name in native_sources],
         *[ROOT / row["object"] for row in rows], "-o", binary], BUILD / "scheduler-link.log")
    manifest = {"binary": str(binary.relative_to(ROOT)),
                "sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
                "native_stack_bytes": 0x40000, "original_sdk_stack_bytes": 0x1000,
                "device_test": "pending", "inputs": {
                    source: hashlib.sha256((ROOT / source).read_bytes()).hexdigest()
                    for source in [*sources, *["android64/ilp32/" + name for name in native_sources],
                                   "android64/ilp32/compile.py", "android64/ilp32/compatibility.py",
                                   "android64/ilp32/guest_symbols.py", "android64/ilp32/build_scheduler.py"]}}
    for name in ("data_aliases.py", "source_layout.py", "mmio_ir.py"):
        source = "android64/ilp32/" + name
        manifest["inputs"][source] = hashlib.sha256((ROOT / source).read_bytes()).hexdigest()
    manifest["inputs"]["android64/build/ilp32/native-assets.tsv"] = hashlib.sha256((BUILD / "native-assets.tsv").read_bytes()).hexdigest()
    manifest["inputs"]["android64/build/ilp32/font-expected.h"] = hashlib.sha256((BUILD / "font-expected.h").read_bytes()).hexdigest()
    (BUILD / "scheduler-build.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Built {binary.name}: {manifest['sha256']}")


if __name__ == "__main__":
    main()
