"""Build a native silent-device contract check without installing an APK."""
import hashlib
import json
import subprocess
import sys
from compile import BUILD, NDK, ROOT, run


def main():
    sources = ["android64/ilp32/game_audio.cpp", "android64/ilp32/audio_probe.cpp"]
    report = BUILD / "audio-probe-compile.json"
    subprocess.run([sys.executable, str(ROOT / "android64/ilp32/compile.py"), *sources,
                    "--report", str(report)], cwd=ROOT, check=True)
    objects = [ROOT / row["object"] for row in json.loads(report.read_text())["results"] if row["compiled"]]
    if len(objects) != len(sources):
        raise RuntimeError("Audio probe did not compile")
    clang = NDK / "toolchains/llvm/prebuilt/windows-x86_64/bin/clang++.exe"
    binary = BUILD / "sm64ds-native-audio-probe"
    host = ["android64/ilp32/audio_probe_host.cpp", "android64/ilp32/native_audio.cpp", "android64/ilp32/low_stack.S"]
    run([clang, "--target=aarch64-linux-android30", "-std=c++17", "-O2", "-static",
         "-ffunction-sections", "-fdata-sections", "-Wl,--gc-sections", "-Wl,--image-base=0x10000000",
         "-Wl,-z,max-page-size=16384", *host, *objects, "-o", binary], BUILD / "audio-probe-link.log")
    inputs = sources + host + ["android64/build/ilp32/audio-catalog.h"]
    manifest = {"binary": str(binary.relative_to(ROOT)), "sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
                "audible_output": False, "inputs": {path: hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in inputs}}
    (BUILD / "audio-probe-build.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest))


if __name__ == "__main__":
    main()
