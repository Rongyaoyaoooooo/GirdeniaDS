"""Exercise the original SDK alarm queue on the Android monotonic clock."""
import hashlib
import json
import subprocess
import sys
from compile import BUILD, NDK, ROOT, run

def main():
    sources = ["android64/ilp32/events_probe.cpp", "android64/ilp32/game_events.cpp",
               "decomp/src/engine/os/OS_Alarm.cpp", "decomp/src/engine/os/OS_Interrupt.cpp",
               "decomp/src/OSi_SetTimerReserved.c"]
    report = BUILD / "events-compile.json"
    subprocess.run([sys.executable, str(ROOT / "android64/ilp32/compile.py"), *sources,
                    "--mmio", "native", "--report", str(report)], cwd=ROOT, check=True)
    rows = json.loads(report.read_text(encoding="utf-8"))["results"]
    clang = NDK / "toolchains/llvm/prebuilt/windows-x86_64/bin/clang++.exe"
    hosts = ["events_host.cpp", "native_clock.cpp", "native_context.cpp", "native_context.S",
             "low_stack.S", "native_mmio.cpp"]
    graphics = json.loads((ROOT / "android64/build/graphics/objects.json").read_text())[:10]
    binary = BUILD / "sm64ds-native-events-probe"
    run([clang, "--target=aarch64-linux-android30", "-O2", "-std=c++17", "-static",
         "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections", "-Wl,--image-base=0x10000000",
         "-Wl,-z,max-page-size=16384", "-I", "port/ntr/include",
         *[ROOT / "android64/ilp32" / name for name in hosts], *graphics,
         *[ROOT / row["object"] for row in rows], "-o", binary], BUILD / "events-link.log")
    manifest = {"binary": str(binary.relative_to(ROOT)), "sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
                "inputs": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                           for name in sources + ["android64/ilp32/" + name for name in hosts]}}
    (BUILD / "events-build.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest))

if __name__ == "__main__":
    main()
