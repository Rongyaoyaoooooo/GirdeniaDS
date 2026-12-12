"""Build a component test of the production bootstrap overlay loader."""
import hashlib
import json
import subprocess
import sys
from compile import ROOT, BUILD, NDK, run


def main():
    sources = ["android64/ilp32/game_overlays.cpp", "android64/ilp32/overlay_probe.cpp",
               "android64/ilp32/memory_math.cpp", "decomp/src/ui/hud/CapIconMgr.cpp"]
    report = BUILD / "overlay-probe-compile.json"
    subprocess.run([sys.executable, str(ROOT / "android64/ilp32/compile.py"), *sources,
                    "--mmio", "native", "--initializers", "modules", "--report", str(report)],
                   cwd=ROOT, check=True)
    rows = json.loads(report.read_text(encoding="utf-8"))["results"]
    if not all(row["compiled"] for row in rows):
        raise RuntimeError("Overlay component compile failed")
    clang = NDK / "toolchains/llvm/prebuilt/windows-x86_64/bin/clang++.exe"
    binary = BUILD / "sm64ds-native-overlay-probe"
    host_sources = ["android64/ilp32/overlay_host.cpp", "android64/ilp32/native_overlays.cpp",
                    "android64/ilp32/low_stack.S", "android64/build/ilp32/overlay-ids.S",
                    "android64/build/ilp32/overlay1-data.S"]
    run([clang, "--target=aarch64-linux-android30", "-std=c++17", "-O2", "-static",
         "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections",
         "-Wl,--image-base=0x10000000", "-Wl,-z,max-page-size=16384", *host_sources,
         *[ROOT / row["object"] for row in rows], "-o", binary], BUILD / "overlay-probe-link.log")
    manifest = {"binary": str(binary.relative_to(ROOT)), "sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
                "device_test": "pending", "inputs": {source: hashlib.sha256((ROOT / source).read_bytes()).hexdigest()
                    for source in [*sources, *host_sources, "android64/build/ilp32/overlay-catalog.h",
                                   "android64/ilp32/prepare_overlay_catalog.py", "android64/ilp32/build_overlays.py"]}}
    (BUILD / "overlay-probe-build.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
