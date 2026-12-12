"""Shared explicit ELF64 static link for low-address native game components."""
import json
from pathlib import Path
from compile import BUILD, NDK, ROOT, run

def link(stem, host_sources, direct, library, scripts=(), extra_sources=()):
    clang = NDK / "toolchains/llvm/prebuilt/windows-x86_64/bin/clang++.exe"
    hosts = []
    for source in ["android64/ilp32/" + name for name in host_sources] + list(extra_sources):
        target = Path("android64/build/ilp32") / (stem + "-" + Path(source).name + ".o")
        run([clang, "--target=aarch64-linux-android30", "-std=c++17", "-O2",
             "-ffunction-sections", "-fdata-sections", "-I", "port/ntr/include",
             "-c", source, "-o", target], BUILD / (stem + "-" + Path(source).name + ".log"))
        hosts.append(target)
    graphics = json.loads((ROOT / "android64/build/graphics/objects.json").read_text(encoding="utf-8"))[:10]
    hosts += [Path(path).relative_to(ROOT) for path in graphics]
    toolchain = NDK / "toolchains/llvm/prebuilt/windows-x86_64"
    libraries = toolchain / "sysroot/usr/lib/aarch64-linux-android"
    runtime = toolchain / "lib/clang/18/lib/linux"
    binary = Path("android64/build/ilp32") / ("sm64ds-native-" + stem)
    arguments = ["-EL", "-maarch64elf", "-static", "--threads=1", "--gc-sections", "--error-limit=0", "--no-demangle",
                 "--image-base=0x10000000", "-z", "max-page-size=16384", "-z", "noexecstack",
                 "-Map=android64/build/ilp32/" + stem + ".map",
                 *[value for path in scripts for value in ("-T", path)],
                 "-L" + str(libraries / "30"), "-L" + str(libraries), "-L" + str(runtime),
                 "-L" + str(runtime / "aarch64"), libraries / "30/crtbegin_static.o", *hosts,
                 *direct, "--start-lib", *library, "--end-lib", "--start-group", "-lc++", "-lm", "-lc",
                 "-l:libunwind.a", "-l:libclang_rt.builtins-aarch64-android.a", "--end-group",
                 libraries / "30/crtend_android.o", "-o", binary]
    response = Path("android64/build/ilp32") / (stem + "-link.rsp")
    (ROOT / response).write_text("\n".join('"' + str(v).replace("\\", "/") + '"' for v in arguments), encoding="utf-16")
    run([clang.with_name("ld.lld.exe"), "@" + str(response)], BUILD / (stem + "-link.log"))
    return binary, hosts
