"""Link the real BOOT/title scenes and inventory remaining native platform symbols.

No unresolved symbol is ignored or replaced with a successful dummy function.
An unsuccessful link produces a structured frontier for the next porting step.
"""
import json
import hashlib
from pathlib import Path
import re
import subprocess
import sys
import argparse
from collections import defaultdict

from compile import BUILD, NDK, ROOT, run


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inventory", type=Path, default=BUILD / "boot-compile.json")
    parser.add_argument("--rom", type=Path, help="Rebuild verified data with the actual linked source inventory")
    args = parser.parse_args()
    report = BUILD / "entry-compile.json"
    subprocess.run([sys.executable, str(ROOT / "android64/ilp32/compile.py"),
                    "android64/ilp32/engine_entry.cpp", "android64/ilp32/memory_math.cpp",
                    "android64/ilp32/heap_storage.cpp",
                    "android64/ilp32/game_startup.cpp",
                    "android64/ilp32/game_frame_native.cpp",
                    "android64/ilp32/game_events.cpp",
                    "android64/ilp32/game_filesystem.cpp",
                    "android64/ilp32/game_overlays.cpp",
                    "android64/ilp32/game_audio.cpp",
                    "android64/ilp32/game_archive_data.cpp",
                    "android64/ilp32/game_fatal.cpp",
                    "android64/ilp32/game_math_runtime.cpp",
                    "android64/ilp32/game_dispatch_data.cpp",
                    "android64/ilp32/game_backup.cpp",
                    "android64/ilp32/game_message_ique.cpp",
                    "android64/ilp32/game_title_text.cpp",
                    "android64/ilp32/game_module_guards.cpp",
                    "decomp/src/game/player/d_a_ply_methods.cpp",
                    "android64/ilp32/graphics_primitives.cpp",
                    "android64/ilp32/initializer_adapters.cpp",
                    "decomp/src/func_0201a2f8.cpp",
                    "decomp/src/engine/os/OS_Alarm.cpp",
                    "decomp/src/engine/sound/Sound.cpp",
                    "decomp/src/engine/sound/SoundEngine.cpp",
                    "decomp/src/engine/link/unit0203d7b8.cpp",
                    "decomp/src/engine/view/d_camera.cpp",
                    "decomp/src/Message.cpp", "decomp/src/Message2.cpp",
                    "decomp/src/ui/messages/_ZN7Message8LoadTextEv.cpp",
                    "decomp/src/ui/menus/unit020b413c.cpp",
                    "decomp/src/ui/menus/unit020b797c.cpp",
                    "decomp/src/unnamed/ov007/func_ov007_020b697c.c",
                    "decomp/src/unnamed/ov007/func_ov007_020b6a84.c",
                    "decomp/src/unnamed/ov007/func_ov007_020bd1c0.c",
                    "decomp/src/unnamed/arm9/0206/func_02064fe8.c",
                    "--mmio", "native", "--initializers", "modules",
                    "--report", str(report)], cwd=ROOT, check=True)
    rows = json.loads(args.inventory.read_text(encoding="utf-8"))["results"]
    entries = json.loads(report.read_text(encoding="utf-8"))["results"]
    recompiled = {row["source"] for row in entries}
    rows = [row for row in rows if row["source"] not in recompiled] + entries
    if args.rom:
        sources = BUILD / "engine-source-inventory.json"
        sources.write_text(json.dumps({"results": [row for row in rows
                          if Path(row["source"]).parts[0] == "decomp"]}), encoding="utf-8")
        subprocess.run([sys.executable, "android64/ilp32/prepare_engine_data.py",
                        str(args.rom.resolve()), "--inventory", str(sources)], cwd=ROOT, check=True)
    replaced = {"OS_Terminate", "FS_Rom", "OS_Tick", "LoadOverlay", "UnloadOverlay",
                "CARD_Common", "CARD_Rom", "CARD_IdentifyBackup", "CARD_GetBackupTotalSize",
                "CARD_GetCurrentBackupType", "func_02060484", "func_02060558", "OS_SpinLock",
                "func_02017e94", "func_02018c00", "func_02013f4c",
                "GX_SendFifo48B", "GXi_NopClearFifo128_", "fabs", "copysign"}
    objects = list(dict.fromkeys(Path(row["object"]) for row in rows if row["compiled"]
                                and Path(row["source"]).stem not in replaced))
    clang = NDK / "toolchains/llvm/prebuilt/windows-x86_64/bin/clang++.exe"
    host_objects = []
    for name in ("engine_host.cpp", "low_stack.S", "native_context.cpp", "native_context.S", "native_filesystem.cpp",
                 "native_overlays.cpp", "native_audio.cpp", "native_clock.cpp", "native_math_runtime.cpp",
                 "native_backup.cpp", "native_display.cpp",
                 "native_mmio.cpp", "native_cache.cpp", "native_vram.cpp"):
        target = Path("android64/build/ilp32") / (name + ".o")
        run([clang, "--target=aarch64-linux-android30", "-std=c++17", "-O2",
             "-ffunction-sections", "-fdata-sections", "-I", "port/ntr/include", "-c", "android64/ilp32/" + name,
             "-o", target], BUILD / (name + "-compile.log"))
        host_objects.append(target)
    graphics = json.loads((ROOT / "android64/build/graphics/objects.json").read_text(encoding="utf-8"))
    host_objects += [Path(path).relative_to(ROOT) for path in graphics[:10]]
    ppu_object = Path("android64/build/ilp32/engine-ppu_sub.o")
    run([clang, "--target=aarch64-linux-android30", "-std=c++17", "-O2", "-fno-strict-aliasing", "-fms-extensions",
         "-DPORT_ROM_CLEAN", "-ffunction-sections", "-fdata-sections", "-I", "port/ntr/include", "-I", "port",
         "-c", "port/ntr/ppu_sub.cpp", "-o", ppu_object], BUILD / "engine-ppu_sub-compile.log")
    host_objects += [ppu_object, Path("android64/build/ilp32/boot-rt.o")]
    imported = Path("android64/build/ilp32/imported-data.o")
    run([clang, "--target=aarch64-linux-android30", "-c", "android64/build/ilp32/imported-data.S", "-o", imported],
        BUILD / "imported-data-compile.log")
    host_objects.append(imported)
    host_objects.append(Path("android64/build/ilp32/startup-data.o"))
    host_objects.append(Path("android64/build/ilp32/message-data.o"))
    host_objects += [Path("android64/build/ilp32/title-data.o"), Path("android64/build/ilp32/title-bss.o")]
    host_objects.append(Path("android64/build/ilp32/title-main-data.o"))
    for name in ("overlay-ids", "overlay1-data"):
        target = Path("android64/build/ilp32") / (name + ".o")
        run([clang, "--target=aarch64-linux-android30", "-c", str(target.with_suffix(".S")), "-o", target],
            BUILD / (name + "-compile.log"))
        host_objects.append(target)
    # Link directly with ASCII relative paths. Clang's automatic Windows long
    # command response file corrupts Unicode NDK/TEMP paths on this host.
    toolchain = NDK / "toolchains/llvm/prebuilt/windows-x86_64"
    libraries = toolchain / "sysroot/usr/lib/aarch64-linux-android"
    runtime = toolchain / "lib/clang/18/lib/linux"
    # Uninitialized cartridge globals retain their original, zeroed addresses.
    # Initialized data are not supplied this way: they need verified ROM imports
    # and native pointer relocation before the engine can be executed.
    aliases, alias_rules = [], []
    groups = defaultdict(list)
    for line in (ROOT / "decomp/config/arm9/symbols.txt").read_text(encoding="utf-8").splitlines():
        match = re.match(r'(\S+) kind:bss addr:(0x[\da-f]+)', line)
        if match:
            groups[match[2]].append(match[1])
    native_definitions = {symbol for row in rows if row["compiled"] for symbol in row["defined_symbols"]}
    canonical_groups = []
    for address, symbols in groups.items():
        owners = sorted((symbol for symbol in symbols if symbol in native_definitions),
                        key=lambda name: (name.startswith("data_"), name))
        if owners:
            canonical = owners[0]
            for symbol in symbols:
                if symbol not in native_definitions:
                    alias_rules.append(f"PROVIDE_HIDDEN({symbol} = {canonical});")
            if len(symbols) > 1:
                canonical_groups.append({"eu_address": address, "canonical": canonical,
                                         "aliases": symbols, "native_definitions": owners})
        else:
            for symbol in symbols:
                aliases += [f".weak {symbol}", f".hidden {symbol}", f".set {symbol}, {address}"]
    (BUILD / "bss-aliases.ld").write_text("\n".join(alias_rules) + "\n", encoding="utf-8")
    (BUILD / "bss-alias-groups.json").write_text(json.dumps(canonical_groups, indent=2), encoding="utf-8")
    alias_source = BUILD / "bss-aliases.S"
    alias_source.write_text("\n".join(aliases) + '\n.section .note.GNU-stack,"",%progbits\n', encoding="utf-8")
    alias_object = Path("android64/build/ilp32/bss-aliases.o")
    run([clang, "--target=aarch64-linux-android30", "-c", alias_source, "-o", alias_object],
        BUILD / "bss-aliases-compile.log")
    host_objects.append(alias_object)
    flags = ["-EL", "-maarch64elf", "-static", "--threads=1", "--gc-sections", "--error-limit=0", "--no-demangle",
             "--image-base=0x10000000", "-z", "max-page-size=16384", "-z", "noexecstack",
             "-T", "android64/ilp32/init32_modules.ld", "-Map=android64/build/ilp32/engine.map",
             "-T", "android64/build/ilp32/bss-aliases.ld",
             "-T", "android64/build/ilp32/native-data-aliases.ld",
             "-L" + str(libraries / "30"), "-L" + str(libraries), "-L" + str(runtime),
             "-L" + str(runtime / "aarch64"),
             libraries / "30/crtbegin_static.o", *host_objects]
    arguments = BUILD / "engine-link.rsp"
    # Clang response-file quoting, not shell interpolation.
    arguments.write_text("\n".join('"' + str(v).replace("\\", "/") + '"' for v in [
        *flags, "--start-lib", *objects, "--end-lib", "--start-group", "-lc++", "-lm", "-lc",
        "-l:libunwind.a", "-l:libclang_rt.builtins-aarch64-android.a", "--end-group",
        libraries / "30/crtend_android.o", "-o", "android64/build/ilp32/sm64ds-native-engine"]),
        encoding="utf-16")
    command = subprocess.run([str(clang.with_name("ld.lld.exe")), "@android64/build/ilp32/engine-link.rsp"], cwd=ROOT, capture_output=True,
                             encoding="utf-8", errors="replace")
    log = command.stdout + command.stderr
    (BUILD / "engine-link.log").write_text(log, encoding="utf-8")
    unresolved = sorted(set(re.findall(r'undefined (?:hidden )?symbol: (.+)', log)))
    duplicates = sorted(set(re.findall(r'duplicate symbol: (.+)', log)))
    frontier = {"linked": command.returncode == 0, "object_count": len(objects),
                "inventory": str(args.inventory), "runnable": False,
                "undefined_count": len(unresolved), "undefined_symbols": unresolved,
                "duplicate_symbols": duplicates}
    (BUILD / "engine-frontier.json").write_text(json.dumps(frontier, indent=2), encoding="utf-8")
    if command.returncode == 0:
        binary = BUILD / "sm64ds-native-engine"
        inputs = list(dict.fromkeys([*host_objects, *objects]))
        manifest = {"binary": str(binary.relative_to(ROOT)),
                    "sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
                    "size": binary.stat().st_size, "inventory": str(args.inventory),
                    "native_instructions": "AArch64", "game_pointer_bytes": 4,
                    "inputs": [{"path": str(path), "sha256": hashlib.sha256((ROOT / path).read_bytes()).hexdigest()}
                               for path in inputs],
                    "link_arguments_sha256": hashlib.sha256(arguments.read_bytes()).hexdigest()}
        (BUILD / "engine-build.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({k: v for k, v in frontier.items() if k != "undefined_symbols"}, indent=2))
    return command.returncode


if __name__ == "__main__":
    raise SystemExit(main())
