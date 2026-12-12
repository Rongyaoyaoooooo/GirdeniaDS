"""Build original SDK geometry/FX/fade code against the native NTR renderer."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from compile import BUILD, NDK, ROOT, run


def main():
    sources = ["android64/ilp32/graphics_probe.cpp", "android64/ilp32/graphics_primitives.cpp",
               "android64/ilp32/memory_math.cpp", "decomp/src/cstd.cpp",
               "decomp/src/runtime/graphics/fader/d_fader.cpp", "decomp/src/ApproachAngle.cpp",
               "decomp/src/engine/gx/GX_Init.cpp", "decomp/src/engine/gx/G3X.cpp",
               "decomp/src/engine/gx/GX_g3imm.c"]
    report = BUILD / "graphics-sdk-compile.json"
    subprocess.run([sys.executable, str(ROOT / "android64/ilp32/compile.py"), *sources,
                    "--runtime", "native", "--mmio", "native", "--report", str(report)], cwd=ROOT, check=True)
    rows = json.loads(report.read_text(encoding="utf-8"))["results"]
    graphics = json.loads((ROOT / "android64/build/graphics/objects.json").read_text(encoding="utf-8"))
    # Host resource-preview objects are not part of the game SDK probe.
    objects = [ROOT / row["object"] for row in rows] + [Path(path) for path in graphics[:10]]
    clang = NDK / "toolchains/llvm/prebuilt/windows-x86_64/bin/clang++.exe"
    native = ["graphics_host.cpp", "native_mmio.cpp", "native_cache.cpp", "native_palette.cpp", "low_stack.S"]
    binary = BUILD / "sm64ds-native-graphics-sdk-probe"
    run([clang, "--target=aarch64-linux-android30", "-std=c++17", "-O2", "-static",
         "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections",
         "-Wl,--image-base=0x10000000", "-Wl,-z,max-page-size=16384",
         "-I", ROOT / "port/ntr/include", *[ROOT / "android64/ilp32" / name for name in native],
         *objects, "-o", binary], BUILD / "graphics-sdk-link.log")
    manifest = {"binary": str(binary.relative_to(ROOT)), "sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
                "device_test": "pending", "mmio_accesses": sum(row["native_mmio_accesses"] for row in rows),
                "inputs": {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
                           for path in [*sources, *["android64/ilp32/" + name for name in native],
                                        "android64/ilp32/compile.py", "android64/ilp32/mmio_ir.py"]}}
    (BUILD / "graphics-sdk-build.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(f"Built {binary.name}; {manifest['mmio_accesses']} register/volatile accesses routed")


if __name__ == "__main__":
    main()
