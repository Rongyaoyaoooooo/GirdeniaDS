"""Generate the iQue asset catalog from the user's local ASMC cartridge dump."""

import argparse
import hashlib
import json
from pathlib import Path, PurePosixPath
import struct
import sys
import tempfile


ROOT = Path(__file__).resolve().parent.parent


def discover_handle_table(overlay, assets):
    """Find a unique maximal array of pointers to existing NitroFS paths."""
    valid_pointers = set()
    data = bytes(overlay.data)
    for asset in assets:
        needle = asset.path.encode("ascii") + b"\0"
        start = 0
        while True:
            offset = data.find(needle, start)
            if offset < 0:
                break
            valid_pointers.add(overlay.ramAddress + offset)
            start = offset + len(needle)

    runs = []
    begin = None
    for offset in range(0, len(data) - 3, 4):
        pointer = struct.unpack_from("<I", data, offset)[0]
        if pointer in valid_pointers:
            if begin is None:
                begin = offset
        elif begin is not None:
            runs.append((begin, (offset - begin) // 4))
            begin = None
    if begin is not None:
        runs.append((begin, (len(data) // 4 * 4 - begin) // 4))
    candidates = sorted((row for row in runs if row[1] >= 512),
                        key=lambda row: row[1], reverse=True)
    if len(candidates) != 1:
        raise ValueError(f"Expected one resource pointer table, found {candidates}")
    offset, count = candidates[0]
    return overlay.ramAddress + offset, count


def write_catalog(rom_path, output, ndspy_root):
    sys.path.insert(0, str(ndspy_root))
    sys.path.insert(0, str(ROOT / "decomp/tools"))
    import ndspy.rom
    import asset_catalog

    blob = rom_path.read_bytes()
    if len(blob) < 0x200 or blob[12:16] != b"ASMC" or blob[30] != 0:
        raise ValueError("This import path currently supports ASMC revision 0")
    rom = ndspy.rom.NintendoDSRom(blob)
    assets = []
    for file_id, payload in enumerate(rom.files):
        name = rom.filenames.filenameOf(file_id)
        if name is not None:
            name = name.replace("\\", "/")
            path = PurePosixPath(name)
            if path.is_absolute() or ".." in path.parts or ":" in name:
                raise ValueError(f"Unsafe resource path {name!r}")
            assets.append(asset_catalog.Asset(file_id, name, len(payload)))

    overlay = rom.loadArm9Overlays()[0]
    table_address, table_count = discover_handle_table(overlay, assets)
    handles = asset_catalog.handles_from_overlay(
        overlay, assets, table_address=table_address, count=table_count)
    report = {
        "rom_code": "ASMC",
        "revision": 0,
        "rom_sha256": hashlib.sha256(blob).hexdigest(),
        "named_files": len(assets),
        "runtime_handles": len(handles),
        "overlay0_base": f"0x{overlay.ramAddress:08x}",
        "handle_table_address": f"0x{table_address:08x}",
        "handle_biases": sorted({entry.handle - entry.file_id for entry in handles}),
        "chinese_message_resources": [
            entry.path for entry in assets if "message/" in entry.path and "_zh" in entry.path],
        "status": "resource mapping validated, engine ROM data adaptation pending",
    }
    if output.exists():
        marker = output / "ique-import.json"
        if not marker.is_file() or json.loads(marker.read_text(encoding="utf-8")) != report:
            raise ValueError(f"Existing output belongs to another import: {output}")
        extracted = output / "extracted/dsd/files"
        for asset in assets:
            destination = extracted.joinpath(*PurePosixPath(asset.path).parts)
            if not destination.is_file() or destination.read_bytes() != rom.files[asset.file_id]:
                raise ValueError(f"Existing import contains a missing or modified file: {asset.path}")
        if asset_catalog.read_manifest(output / "build/assets/files.tsv") != assets:
            raise ValueError("Existing NitroFS manifest differs from the cartridge")
        if asset_catalog.read_handles(output / "build/assets/handles.tsv") != handles:
            raise ValueError("Existing resource handles differ from overlay 0")
        return report
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="ique-import-", dir=output.parent) as temporary:
        stage = Path(temporary)
        catalog = stage / "build/assets"
        generated = stage / "build/generated"
        extracted = stage / "extracted/dsd/files"
        extracted.mkdir(parents=True)
        asset_catalog.write_manifest(catalog / "files.tsv", assets)
        asset_catalog.write_handles(catalog / "handles.tsv", handles)
        asset_catalog.write_nitrofs_tables(catalog, rom_path)
        asset_catalog.write_header(generated / "NitroFileId.h", assets, value_attr="file_id",
                                   prefix="NITRO_FILE_ID", enum_name="NitroFileId",
                                   description="iQue raw NitroFS IDs")
        asset_catalog.write_header(generated / "AssetHandle.h", handles, value_attr="handle",
                                   prefix="ASSET_HANDLE", enum_name="AssetHandle",
                                   description="iQue handles verified against overlay 0")
        for asset in assets:
            destination = extracted.joinpath(*PurePosixPath(asset.path).parts)
            destination.parent.mkdir(parents=True, exist_ok=True)
            destination.write_bytes(rom.files[asset.file_id])
        (extracted / "files.txt").write_text(
            "".join(f"{entry.file_id} {entry.size} {entry.path}\n" for entry in assets),
            encoding="ascii")
        (stage / "ique-import.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
        # Publish only a complete import. The temporary context cleans up failures.
        stage.rename(output)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--ndspy-root", type=Path, default=ROOT.parent / "ndspy")
    args = parser.parse_args()
    print(json.dumps(write_catalog(args.rom.resolve(), args.output.resolve(),
                                   args.ndspy_root.resolve()), indent=2))


if __name__ == "__main__":
    main()
