"""Link an original BOOT graphics component, stopping before audio/jobs."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from compile import BUILD, NDK, ROOT, run


def main():
    sources = ["android64/ilp32/boot_graphics_probe.cpp", "android64/ilp32/memory_math.cpp"]
    report = BUILD / "boot-graphics-compile.json"
    subprocess.run([sys.executable, str(ROOT / "android64/ilp32/compile.py"), *sources,
                    "--mmio", "native", "--report", str(report)], cwd=ROOT, check=True)
    rows = json.loads((BUILD / "full-native-compile.json").read_text())["results"]
    rows += json.loads(report.read_text())["results"]
    replaced = {"boot_graphics_probe", "memory_math", "Sound", "Sound2", "func_0201a2f8", "func_0201a244",
                "MI_Dma", "fabs", "copysign"}
    objects = list(dict.fromkeys(Path(row["object"]) for row in rows if row["compiled"]
                                and Path(row["source"]).stem not in replaced))
    probe_objects = [Path(row["object"]) for row in json.loads(report.read_text())["results"]]
    clang = NDK / "toolchains/llvm/prebuilt/windows-x86_64/bin/clang++.exe"
    host_objects = []
    for name in ("boot_graphics_host.cpp", "low_stack.S", "native_mmio.cpp"):
        target = Path("android64/build/ilp32") / (name + ".o")
        run([clang, "--target=aarch64-linux-android30", "-std=c++17", "-O2",
             "-ffunction-sections", "-fdata-sections", "-I", "port/ntr/include", "-c", "android64/ilp32/" + name,
             "-o", target], BUILD / (name + "-compile.log"))
        host_objects.append(target)
    for name in ("ppu_sub", "rt"):
        target = Path("android64/build/ilp32") / ("boot-" + name + ".o")
        run([clang, "--target=aarch64-linux-android30", "-std=c++17", "-O2", "-fno-strict-aliasing", "-fms-extensions",
             "-DPORT_ROM_CLEAN", "-ffunction-sections", "-fdata-sections", "-I", "port/ntr/include", "-I", "port",
             "-c", "port/ntr/" + name + ".cpp",
             "-o", target], BUILD / ("boot-" + name + "-compile.log"))
        host_objects.append(target)
    graphics = json.loads((ROOT / "android64/build/graphics/objects.json").read_text(encoding="utf-8"))
    host_objects += [Path(path).relative_to(ROOT) for path in graphics[:10]]
    host_objects += [Path("android64/build/ilp32/imported-data.o"), Path("android64/build/ilp32/bss-aliases.o")]
    toolchain = NDK / "toolchains/llvm/prebuilt/windows-x86_64"
    libraries = toolchain / "sysroot/usr/lib/aarch64-linux-android"
    runtime = toolchain / "lib/clang/18/lib/linux"
    binary = Path("android64/build/ilp32/sm64ds-native-boot-graphics-probe")
    arguments = ["-EL", "-maarch64elf", "-static", "--gc-sections", "--error-limit=0", "--no-demangle",
                 "--image-base=0x10000000", "-z", "max-page-size=16384", "-z", "noexecstack",
                 "-Map=android64/build/ilp32/boot-graphics.map",
                 "-L" + str(libraries / "30"), "-L" + str(libraries), "-L" + str(runtime),
                 "-L" + str(runtime / "aarch64"), libraries / "30/crtbegin_static.o", *host_objects,
                 *probe_objects, "--start-lib", *objects, "--end-lib", "--start-group", "-lc++", "-lm", "-lc",
                 "-l:libunwind.a", "-l:libclang_rt.builtins-aarch64-android.a", "--end-group",
                 libraries / "30/crtend_android.o", "-o", binary]
    response = BUILD / "boot-graphics-link.rsp"
    response.write_text("\n".join('"' + str(v).replace("\\", "/") + '"' for v in arguments), encoding="utf-16")
    run([clang.with_name("ld.lld.exe"), "@android64/build/ilp32/boot-graphics-link.rsp"], BUILD / "boot-graphics-link.log")
    manifest = {"binary": str(binary), "sha256": hashlib.sha256((ROOT / binary).read_bytes()).hexdigest(),
                "scope": "original BOOT InitResources up to first audio request; no job or complete scene",
                "inputs": {str(path): hashlib.sha256((ROOT / path).read_bytes()).hexdigest()
                           for path in [*sources, "android64/ilp32/boot_graphics_host.cpp",
                                        "android64/ilp32/native_mmio.cpp", "android64/ilp32/low_stack.S",
                                        "android64/build/ilp32/imported-data.json", *probe_objects, *objects, *host_objects]}}
    (BUILD / "boot-graphics-build.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("Built original BOOT graphics component")


if __name__ == "__main__":
    main()
