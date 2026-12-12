"""Link the ASMC Message boundary with original filesystem, decoder and layout."""
import hashlib
import json
import subprocess
import sys
from compile import BUILD, ROOT
from native_link import link
from prepare_boot_data import ROM_SHA256


def main():
    sources = ["android64/ilp32/message_probe.cpp", "android64/ilp32/game_message_ique.cpp",
        "decomp/src/Message2.cpp", "decomp/src/ui/messages/_ZN7Message14SetTextGlobalsEv.cpp",
        "decomp/src/engine/save/SaveData.cpp"]
    report = BUILD / "message-compile.json"
    subprocess.run([sys.executable, str(ROOT / "android64/ilp32/compile.py"), *sources, "--report", str(report)], cwd=ROOT, check=True)
    rows = json.loads(report.read_text(encoding="utf-8"))["results"]
    filesystem = json.loads((BUILD / "filesystem-compile.json").read_text(encoding="utf-8"))["results"]
    library = [row["object"] for row in filesystem if row["source"].replace("\\", "/") not in
               ("android64/ilp32/filesystem_probe.cpp", "android64/ilp32/font_storage.cpp")]
    native = ["message_host.cpp", "native_filesystem.cpp", "native_context.cpp", "native_context.S", "low_stack.S", "native_cache.cpp"]
    direct = [row["object"] for row in rows] + ["android64/build/ilp32/message-data.o", "android64/build/ilp32/startup-data.o"]
    binary, hosts = link("message-probe", native, direct, library)
    inputs = [*sources, *["android64/ilp32/" + name for name in native], *direct, *library,
              "android64/ilp32/message_externalize.json", "android64/build/ilp32/message-fixtures.h"]
    manifest = {"binary": str(binary), "sha256": hashlib.sha256((ROOT / binary).read_bytes()).hexdigest(),
        "rom_sha256": ROM_SHA256, "inputs": {name: hashlib.sha256((ROOT / name).read_bytes()).hexdigest() for name in inputs}}
    (BUILD / "message-build.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in manifest.items() if key != "inputs"}, indent=2))


if __name__ == "__main__": main()
