"""Resolve the decompiled engine's asset handles by path in the ASMC catalog.

The engine uses the source baseline's handle numbers, while the Chinese ROM
has its own handle order. Matching paths prevents a shifted handle from loading
an unrelated file. This does not rename language resources or alter the ROM.
"""
import ast
import csv
import hashlib
import json
from pathlib import Path
import re
from prepare_boot_data import ROOT, ROM_SHA256


def main():
    source = ROOT / "decomp/src/runtime/filesystem/InitializeAssetHandleTable.c"
    text = source.read_text(encoding="utf-8")
    match = re.search(r'sAssetPaths\[ASSET_HANDLE_COUNT\]\s*=\s*\{(.*?)\};', text, re.S)
    if not match:
        raise ValueError("Review the changed source asset table")
    paths = [ast.literal_eval(value) for value in re.findall(r'"(?:[^"\\]|\\.)*"', match[1])]
    count = int(re.search(r'ASSET_HANDLE_COUNT\s*=\s*(0x[\da-f]+)', text)[1], 16)
    if len(paths) != count or len(set(paths)) != count:
        raise ValueError("Source asset table is incomplete or contains duplicate handles")
    imported = ROOT / "android64/build/ique-assets"
    marker = json.loads((imported / "ique-import.json").read_text(encoding="utf-8"))
    if marker["rom_sha256"] != ROM_SHA256:
        raise ValueError("Unexpected regional resource import")
    with (imported / "build/assets/files.tsv").open(encoding="utf-8", newline="") as stream:
        by_path = {row["path"]: row for row in csv.DictReader(stream, delimiter="\t")}
    with (imported / "build/assets/handles.tsv").open(encoding="utf-8", newline="") as stream:
        ique_handles = {row["path"]: int(row["handle"]) for row in csv.DictReader(stream, delimiter="\t")}
    output = ROOT / "android64/build/ilp32"
    missing = [path for path in paths if path not in by_path]
    if missing:
        (output / "engine-missing-paths.json").write_text(json.dumps(missing, indent=2), encoding="utf-8")
        raise ValueError(f"Source resources missing from the cartridge: {len(missing)}")
    differences = []
    with (output / "engine-handles.tsv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream, delimiter="\t", lineterminator="\n")
        writer.writerow(["handle", "hex_handle", "file_id", "hex_file_id", "path", "kind", "size"])
        for handle, path in enumerate(paths):
            row = by_path[path]
            file_id = int(row["file_id"])
            payload = imported / "extracted/dsd/files" / path
            if payload.stat().st_size != int(row["size"]):
                raise ValueError(f"Resource size differs: {path}")
            writer.writerow([handle, f"0x{handle:04x}", file_id, f"0x{file_id:04x}", path, row["kind"], row["size"]])
            regional = ique_handles.get(path)
            if regional != handle:
                differences.append({"path": path, "source_handle": handle, "ique_handle": regional})
    report = {"rom_sha256": ROM_SHA256,
              "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
              "source_handles": count, "resolved_by_exact_path": count, "missing_paths": 0,
              "different_regional_handles": len(differences), "differences": differences,
              "language_remapping": False}
    (output / "engine-handles.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "differences"}))


if __name__ == "__main__":
    main()
