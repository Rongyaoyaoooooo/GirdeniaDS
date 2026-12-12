"""Retain the first compiler diagnostics for representative full-engine units."""

import argparse
import json
from pathlib import Path
import subprocess

from build import NDK_DEFAULT, ROOT


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ndk", type=Path, default=NDK_DEFAULT)
    args = parser.parse_args()
    build = ROOT / "android64/build"
    output = build / "engine-audit"
    output.mkdir(parents=True, exist_ok=True)
    compiler = args.ndk / "toolchains/llvm/prebuilt/windows-x86_64/bin/clang++.exe"
    sources = [
        "src/runtime/actor/d_actor.cpp",
        "src/game/stages/d_s_boot.cpp",
        "src/game/stages/d_s_boot_methods.cpp",
        "src/game/stages/d_s_stage_methods.cpp",
        "src/game/player/d_a_ply.cpp",
        "src/game/player/d_a_ply_methods.cpp",
        "src/engine/model/ModelComponents.cpp",
        "src/runtime/graphics/fader/d_fader.cpp",
    ]
    rows = []
    for index, source in enumerate(sources):
        command = [compiler, "--target=aarch64-linux-android30", "-std=c++17",
                   "-fsyntax-only", "-ferror-limit=6", "-Wno-unknown-pragmas",
                   "-DSM64DS_PLATFORM_ANDROID=1", "-include", build / "include/types.h",
                   "-I", build / "include", "-I", ROOT / "decomp/include",
                   ROOT / "decomp" / source]
        result = subprocess.run([str(part) for part in command], cwd=ROOT,
                                stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                encoding="utf-8", errors="replace")
        log = output / f"unit-{index:02d}.log"
        log.write_text(result.stdout, encoding="utf-8")
        diagnostics = [line.strip() for line in result.stdout.splitlines() if "error:" in line]
        rows.append({"source": source, "compile_exit": result.returncode,
                     "first_errors": diagnostics, "log": log.name})
    report = {"target": "aarch64-linux-android30", "units": rows,
              "successful_units": sum(row["compile_exit"] == 0 for row in rows)}
    (output / "summary.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    for row in rows:
        print(row["source"], "PASS" if row["compile_exit"] == 0 else "BLOCKED")
        if row["first_errors"]:
            print(" ", row["first_errors"][0])


if __name__ == "__main__":
    main()
