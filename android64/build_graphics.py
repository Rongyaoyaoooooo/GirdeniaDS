"""Cross-compile the upstream NTR graphics layer for Android ARM64."""

import argparse
import json
from pathlib import Path

from build import NDK_DEFAULT, ROOT, run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ndk", type=Path, default=NDK_DEFAULT)
    parser.add_argument("--rgdds", action="store_true")
    args = parser.parse_args()
    output = ROOT / "android64/build" / ("graphics-wide" if args.rgdds else "graphics")
    include = output / "include"
    include.mkdir(parents=True, exist_ok=True)
    sse2neon = ROOT.parent / "sse2neon"
    if not (sse2neon / "sse2neon.h").is_file():
        raise RuntimeError("Missing the local sse2neon dependency")
    (include / "emmintrin.h").write_text('#include "sse2neon.h"\n', encoding="utf-8")
    (include / "intrin.h").write_text(
        '#include "graphics_compat.h"\n'
        '#define __rdtsc sm64ds_monotonic_counter\n', encoding="utf-8")
    source_io = (ROOT / "port/ntr/io.cpp").read_text(encoding="utf-8")
    if source_io.count("char namebuf[MAX_PATH];") != 1:
        raise RuntimeError("Review the changed native IO pathname buffer")
    (output / "io.cpp").write_text(
        source_io.replace("char namebuf[MAX_PATH];", "char namebuf[4096];"), encoding="utf-8")
    source_gx = (ROOT / "port/ntr/gx.cpp").read_text(encoding="utf-8")
    win_affinity = """        DWORD_PTR pm = 0, sm = 0;
        unsigned pc = 0;
        if (GetProcessAffinityMask(GetCurrentProcess(), &pm, &sm))
            for (; pm; pm &= pm - 1) ++pc;"""
    posix_affinity = """        cpu_set_t available;
        CPU_ZERO(&available);
        const unsigned pc = sched_getaffinity(0, sizeof available, &available) == 0
            ? static_cast<unsigned>(CPU_COUNT(&available)) : 0;"""
    if source_gx.count(win_affinity) != 1:
        raise RuntimeError("Review the changed graphics worker affinity")
    win_owner = """    static DWORD owner;
    const DWORD me = GetCurrentThreadId();
    if (!owner) owner = me;"""
    if source_gx.count(win_owner) != 1:
        raise RuntimeError("Review the changed graphics thread ownership")
    source_gx = source_gx.replace(win_affinity, posix_affinity).replace(
        win_owner, """    static const std::thread::id owner = std::this_thread::get_id();
    const std::thread::id me = std::this_thread::get_id();""")
    (output / "gx.cpp").write_text("#include <sched.h>\n" + source_gx, encoding="utf-8")
    clang = args.ndk / "toolchains/llvm/prebuilt/windows-x86_64/bin/clang++.exe"
    flags = ["--target=aarch64-linux-android30", "-std=c++17", "-O2", "-g", "-fPIC",
             "-fno-strict-aliasing", "-ffp-contract=off", "-ffunction-sections", "-fdata-sections",
             "-include", "stddef.h", "-include", ROOT / "android64/graphics_compat.h",
             "-I", include, "-I", sse2neon, "-I", ROOT / "android64/build/include",
             "-I", ROOT / "port/ntr/include", "-I", ROOT / "port",
             "-I", ROOT / "android64"]
    sources = [
        "port/ntr/fs.cpp", "port/ntr/lz77.cpp", "port/ntr/bmd.cpp", output / "gx.cpp",
        "port/ntr/smooth.cpp", "port/ntr/texture.cpp", output / "io.cpp",
        "port/ntr/ipc.cpp", "port/ntr/ppu.cpp", "port/ntr/ppu_audit.cpp",
        "android64/ique_files.cpp", "android64/boot_renderer.cpp", "android64/render_probe.cpp",
    ]
    if args.rgdds:
        flags.append("-DNTR_RGDDS")
        sources = sources[:10]
        # Native display capture receives a packed 256x192 SubFramebuffer,
        # even when the 3D renderer is using a 1280-wide render target.
        ppu = (ROOT / "port/ntr/ppu.cpp").read_text(encoding="utf-8")
        start = ppu.index("void ppu_display_capture(")
        stop = ppu.index("port_caphr_keep(src, SCREEN_W",start)+len("port_caphr_keep(src, SCREEN_W")
        capture = ppu[start:stop]
        if capture.count(" * (size_t)SCREEN_W +") != 1:
            raise RuntimeError("Review the display capture stride")
        capture = capture.replace(" * (size_t)SCREEN_W +"," * (size_t)w +").replace(
            "cw, ch, w, h, SCREEN_W,", "cw, ch, w, h, w,").replace(
            "port_caphr_keep(src, SCREEN_W", "port_caphr_keep(src, w")
        (output / "ppu.cpp").write_text(ppu[:start]+capture+ppu[stop:],encoding="utf-8")
        sources[sources.index("port/ntr/ppu.cpp")] = output / "ppu.cpp"
    objects = []
    for index, source in enumerate(sources):
        obj = output / f"graphics-{index:02d}.o"
        run([clang, *flags, "-c", source, "-o", obj], log=output / f"graphics-{index:02d}.log")
        objects.append(obj)
        print("compiled", source, flush=True)
    if args.rgdds:
        return
    executable = output / "sm64ds-render-probe"
    run([clang, "--target=aarch64-linux-android30", "-static-libstdc++", "-Wl,--gc-sections",
         "-Wl,-z,max-page-size=16384", *objects, "-o", executable], log=output / "link.log")
    (output / "objects.json").write_text(json.dumps([str(obj) for obj in objects[:-1]]), encoding="utf-8")
    print("built", executable)


if __name__ == "__main__":
    main()
