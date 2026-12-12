"""Use a separate compiler/VFS directory while the full-engine build runs."""
import hashlib
import json
import sys
import compile as compiler
from compile import ROOT, NDK, run
from prepare_math_fixtures import main as prepare_fixtures


def main():
    prepare_fixtures()
    compiler.BUILD = ROOT / "android64/build/math-runtime"
    build = compiler.BUILD
    sources = ["android64/ilp32/game_math_runtime.cpp", "android64/ilp32/math_runtime_probe.cpp", "android64/ilp32/math_frexp_probe.cpp"]
    saved = sys.argv
    sys.argv = ["compile.py", *sources, "--report", str(build / "compile.json")]
    try:
        if compiler.main(): raise RuntimeError("Math probe did not compile")
    finally:
        sys.argv = saved
    objects = [ROOT / row["object"] for row in json.loads((build / "compile.json").read_text())["results"]]
    clang = NDK / "toolchains/llvm/prebuilt/windows-x86_64/bin/clang++.exe"
    host = ["android64/ilp32/math_runtime_host.cpp", "android64/ilp32/native_math_runtime.cpp", "android64/ilp32/low_stack.S"]
    binary = build / "sm64ds-native-math-runtime-probe"
    run([clang, "--target=aarch64-linux-android30", "-std=c++17", "-O2", "-static", "-ffunction-sections", "-fdata-sections",
         "-Wl,--gc-sections", "-Wl,--image-base=0x10000000", "-Wl,-z,max-page-size=16384", *host, *objects, "-o", binary], build / "link.log")
    inputs = sources + host + ["decomp/src/frexp.c", "android64/build/math-runtime/math-fixtures.h"]
    report = {"binary": str(binary.relative_to(ROOT)), "sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
              "inputs": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in inputs}}
    (build / "build.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report))


if __name__ == "__main__": main()
