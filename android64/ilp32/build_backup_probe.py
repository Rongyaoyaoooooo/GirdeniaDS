"""Compile actual SaveData2 and exercise native EEPROM plus original SDK locks."""
import hashlib
import json
from pathlib import Path
import sys
import compile as compiler
from compile import ROOT
from native_link import link


def main():
    compiler.BUILD = ROOT / "android64/build/backup-runtime"
    build = compiler.BUILD
    sources = ["android64/ilp32/game_backup.cpp", "android64/ilp32/backup_probe.cpp",
               "android64/ilp32/memory_math.cpp", "decomp/src/engine/save/SaveData2.cpp",
               "decomp/src/engine/link/unit0203d7b8.cpp"]
    saved = sys.argv
    sys.argv = ["compile.py", *sources, "--mmio", "native", "--initializers", "modules", "--report", str(build / "compile.json")]
    try:
        if compiler.main(): raise RuntimeError("Backup probe did not compile")
    finally:
        sys.argv = saved
    rows = json.loads((build / "compile.json").read_text())["results"]
    original = json.loads((ROOT / "android64/build/ilp32/full-native-current.json").read_text())["results"]
    replacements = {Path(row["source"]).stem for row in rows}
    replacements.update({"CARD_Common", "CARD_Rom", "CARD_IdentifyBackup", "CARD_GetBackupTotalSize",
                         "CARD_GetCurrentBackupType", "func_02060484", "func_02060558", "OS_SpinLock", "OS_Terminate", "fabs", "copysign"})
    direct = [Path(row["object"]) for row in rows]
    library = [Path(row["object"]) for row in original if row["compiled"] and Path(row["source"]).stem not in replacements]
    hosts = ["backup_probe_host.cpp", "native_backup.cpp", "low_stack.S", "native_context.cpp", "native_context.S", "native_mmio.cpp"]
    binary, host_objects = link("backup-probe", hosts, direct, library)
    inputs = [*sources, *["android64/ilp32/" + name for name in hosts], *direct, *library, *host_objects,
              "android64/ilp32/backup_probe_result.h", "android64/ilp32/build_backup_probe.py"]
    report = {"binary": str(binary), "sha256": hashlib.sha256((ROOT / binary).read_bytes()).hexdigest(),
              "scope": "original SaveData2 with 8192-byte EEPROM file; no title claim",
              "inputs": {str(path): hashlib.sha256((ROOT / path).read_bytes()).hexdigest() for path in inputs}}
    (build / "build.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print("Built original SaveData2 probe " + report["sha256"])


if __name__ == "__main__": main()
