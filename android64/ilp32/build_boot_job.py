"""Link the original BOOT background job with native platform backends."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from compile import BUILD, ROOT
from native_link import link

def main():
    sources = ["android64/ilp32/" + name + ".cpp" for name in (
        "boot_job_probe", "game_startup", "game_events", "game_filesystem", "game_overlays", "game_audio",
        "heap_storage", "memory_math", "graphics_primitives", "initializer_adapters", "game_archive_data", "game_fatal")]
    sources += ["decomp/src/func_0201a2f8.cpp", "decomp/src/engine/os/OS_Alarm.cpp",
                "decomp/src/engine/sound/Sound.cpp", "decomp/src/engine/sound/SoundEngine.cpp",
                "decomp/src/engine/link/unit0203d7b8.cpp",
                "decomp/src/unnamed/arm9/0206/func_02064fe8.c"]
    report = BUILD / "boot-job-compile.json"
    subprocess.run([sys.executable, str(ROOT / "android64/ilp32/compile.py"), *sources,
                    "--mmio", "native", "--initializers", "modules", "--report", str(report)], cwd=ROOT, check=True)
    rows = json.loads(report.read_text(encoding="utf-8"))["results"]
    original = json.loads((BUILD / "full-native-compile.json").read_text(encoding="utf-8"))["results"]
    replaced = {"OS_Tick", "FS_Rom", "LoadOverlay", "UnloadOverlay", "func_02017e94", "func_02018c00",
                "fabs", "copysign", "OS_Terminate", "GX_SendFifo48B", "GXi_NopClearFifo128_", "func_02013f4c"}
    replaced.update(Path(row["source"]).stem for row in rows)
    library = [Path(row["object"]) for row in original if row["compiled"] and Path(row["source"]).stem not in replaced]
    direct = [Path(row["object"]) for row in rows]
    direct += [Path("android64/build/ilp32") / name for name in ("imported-data.o", "bss-aliases.o", "startup-data.o")]
    hosts = ["boot_job_host.cpp", "low_stack.S", "native_context.cpp", "native_context.S", "native_mmio.cpp",
             "native_cache.cpp", "native_clock.cpp", "native_filesystem.cpp", "native_overlays.cpp", "native_audio.cpp"]
    binary, host_objects = link("boot-job-probe", hosts, direct, library,
        extra_sources=["android64/build/ilp32/overlay-ids.S", "android64/build/ilp32/overlay1-data.S"])
    inputs = [*sources, *["android64/ilp32/" + name for name in hosts], *direct, *library, *host_objects,
              "android64/ilp32/compatibility.py", "android64/ilp32/audio_externalize.json", "android64/ilp32/build_boot_job.py"]
    manifest = {"binary": str(binary), "sha256": hashlib.sha256((ROOT / binary).read_bytes()).hexdigest(),
                "scope": "original BOOT background job; not title or complete scene",
                "inputs": {str(p): hashlib.sha256((ROOT / p).read_bytes()).hexdigest() for p in inputs}}
    (BUILD / "boot-job-build.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print("Built original BOOT background job " + manifest["sha256"])

if __name__ == "__main__":
    main()
