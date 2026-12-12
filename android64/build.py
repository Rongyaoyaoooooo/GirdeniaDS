"""Build the first Android ARM64 source slice with the local Android NDK."""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess


ROOT = Path(__file__).resolve().parent.parent
PROJECT = ROOT / "android64"
WORKSPACE = ROOT.parent.parent
import os
NDK_DEFAULT = Path(os.environ["ANDROID_NDK_HOME"])


def run(command, *, log=None):
    result = subprocess.run([str(item) for item in command], cwd=ROOT,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            encoding="utf-8", errors="replace")
    if log:
        log.write_text(result.stdout, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(result.stdout)
    return result.stdout


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ndk", type=Path, default=NDK_DEFAULT)
    args = parser.parse_args()
    build = PROJECT / "build"
    overlay = build / "include"
    overlay.mkdir(parents=True, exist_ok=True)
    toolchain = args.ndk.resolve() / "toolchains/llvm/prebuilt/windows-x86_64/bin"
    clang = toolchain / "clang.exe"
    clangxx = toolchain / "clang++.exe"

    # Only the standard-library typedef guard is changed. Game classes and
    # their layout assertions are preserved for the ABI audit.
    original = ROOT / "decomp/include/types.h"
    types_text = original.read_text(encoding="utf-8")
    if types_text.count("#ifdef _MSC_VER") != 2:
        raise RuntimeError("types.h changed. Review the host typedef overlay before building.")
    types_text = types_text.replace("#ifdef _MSC_VER",
                                  "#if defined(_MSC_VER) || defined(SM64DS_PLATFORM_ANDROID)")
    (overlay / "types.h").write_text(types_text, encoding="utf-8")
    fs_header = (ROOT / "port/ntr/include/ntr/fs.h").read_text(encoding="utf-8")
    fixed_lookup = """inline int32_t fs_id_by_asset(uint32_t asset_id) {
    return static_cast<int32_t>(asset_id) - ASSET_ID_BIAS;
}"""
    if fixed_lookup not in fs_header:
        raise RuntimeError("Review the changed NitroFS asset lookup before building.")
    fs_header = fs_header.replace(fixed_lookup, "int32_t fs_id_by_asset(uint32_t asset_id);")
    (overlay / "ntr").mkdir(exist_ok=True)
    (overlay / "ntr/fs.h").write_text(fs_header, encoding="utf-8")
    flags = ["--target=aarch64-linux-android30", "-O2", "-g", "-fPIC",
             "-DSM64DS_PLATFORM_ANDROID=1", "-fno-strict-aliasing",
             "-include", overlay / "types.h",
             "-I", overlay, "-I", ROOT / "decomp/include",
             "-I", ROOT / "port/ntr/include", "-I", PROJECT]
    sources = [
        "decomp/src/VEC_DotProduct.c",
        "decomp/src/VEC_CrossProduct.c",
        "decomp/src/Matrix3x3_FromQuaternion.c",
        "decomp/src/ApproachAngle.cpp",
        "decomp/src/Timer.cpp",
        "port/hal/os_time.cpp",
        "port/ntr/fs.cpp",
        "port/ntr/lz77.cpp",
        "android64/platform.cpp",
        "android64/arm_division.cpp",
        "android64/ique_files.cpp",
        "android64/native_probe.cpp",
    ]
    objects = []
    for index, source in enumerate(sources):
        compiler = clang if source.endswith(".c") else clangxx
        language = "-std=c11" if source.endswith(".c") else "-std=c++17"
        output = build / f"source-{index:02d}.o"
        run([compiler, *flags, language, "-Wno-unknown-pragmas", "-c", source,
             "-o", output], log=build / f"source-{index:02d}.log")
        objects.append(output)
        print("compiled", source, flush=True)

    executable = build / "sm64ds-native-probe"
    run([clangxx, "--target=aarch64-linux-android30", "-static-libstdc++",
         "-Wl,-z,max-page-size=16384", *objects, "-o", executable])
    # Keep the original layout refusal as evidence. The separate diagnostic
    # binary disables only the ROM layout assertions to measure the divergence.
    strict = subprocess.run(
        [str(item) for item in [clangxx, *flags, "-std=c++17", "-fsyntax-only",
                               "android64/abi_probe.cpp"]],
        cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        encoding="utf-8", errors="replace")
    (build / "abi-strict.log").write_text(strict.stdout, encoding="utf-8")
    run([clangxx, *flags, "-DSM64DS_PLATFORM_PC=1", "-std=c++17",
         "-static-libstdc++", "-Wl,-z,max-page-size=16384", "android64/abi_probe.cpp",
         "-o", build / "sm64ds-abi-probe"], log=build / "abi-build.log")
    manifest = {
        "port_commit": run(["git", "rev-parse", "HEAD"]).strip(),
        "decomp_commit": run(["git", "-C", "decomp", "rev-parse", "HEAD"]).strip(),
        "target": "aarch64-linux-android30",
        "strict_abi_compile_exit": strict.returncode,
        "sources": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest()
                    for name in sources},
        "probe_sha256": hashlib.sha256(executable.read_bytes()).hexdigest(),
        "status": "source slice and resource probe, gameplay pending",
    }
    (build / "build-manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("built", executable)


if __name__ == "__main__":
    main()
