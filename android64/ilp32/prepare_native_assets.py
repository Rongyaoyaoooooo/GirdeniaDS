"""Build validated ROM slices for source handles and the 13 NARC archives."""
import argparse
import csv
import hashlib
import json
import struct
import sys
import zlib
from pathlib import Path
from prepare_boot_data import ROOT, ROM_SHA256


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom")
    args = parser.parse_args()
    blob = Path(args.rom).read_bytes()
    if hashlib.sha256(blob).hexdigest() != ROM_SHA256:
        raise ValueError("Cartridge hash differs from the verified ASMC import")
    sys.path.insert(0, str(ROOT.parent / "ndspy"))
    import ndspy.rom
    import ndspy.narc
    import ndspy.codeCompression
    import ndspy.lz10
    rom = ndspy.rom.NintendoDSRom(blob)
    arm9 = ndspy.codeCompression.decompress(rom.arm9)
    ram_base = rom.arm9RamAddress
    fat = struct.unpack_from("<I", blob, 0x48)[0]
    def file_slice(file_id):
        begin, end = struct.unpack_from("<II", blob, fat + file_id * 8)
        if not 0 <= begin <= end <= len(blob) or blob[begin:end] != bytes(rom.files[file_id]):
            raise ValueError("FAT slice differs from parsed NitroFS resource")
        return begin, end - begin
    def cstring(address):
        offset = address - ram_base
        if not 0 <= offset < len(arm9):
            raise ValueError("Archive string pointer outside ARM9")
        end = arm9.find(b"\0", offset, min(offset + 128, len(arm9)))
        if end < 0:
            raise ValueError("Unterminated archive metadata string")
        return arm9[offset:end].decode("ascii")
    build = ROOT / "android64/build/ilp32"
    mapping = json.loads((build / "ique-arm9-map.json").read_text(encoding="utf-8"))
    rows = [row for row in mapping["symbols"] if row["symbol"] == "data_0208ecf4" and not row["conflicting"]]
    if mapping["rom_sha256"] != ROM_SHA256 or len(rows) != 1:
        raise ValueError("Archive table has no unique regional address candidate")
    table = int(rows[0]["candidates"][0]["ique_address"], 16)
    source_names = ["ar0", "en1", "vs1", "vs2", "vs3", "vs4", "c2d", "ar1", "cee", "cef", "ceg", "cei", "ces"]
    by_path = {rom.filenames.filenameOf(i): i for i in range(len(rom.files))}
    entries, archives = {}, []
    def add(handle, offset, size, path):
        if handle in entries:
            raise ValueError("Overlapping native resource handles")
        payload = blob[offset:offset + size]
        compressed = payload.startswith(b"LZ77")
        if compressed and (len(payload) < 8 or payload[4] != 0x10):
            raise ValueError("Invalid resource compression header")
        decoded = int.from_bytes(payload[5:8], "little") if compressed else size
        expanded = ndspy.lz10.decompress(payload[4:]) if compressed else payload
        if len(expanded) != decoded:
            raise ValueError("Decoded resource size differs from its header")
        entries[handle] = {"handle": handle, "rom_offset": offset, "stored_bytes": size,
                           "decoded_bytes": decoded, "lz77": int(compressed),
                           "crc32": zlib.crc32(expanded), "path": path}
    with (build / "engine-handles.tsv").open(encoding="utf-8", newline="") as stream:
        for row in csv.DictReader(stream, delimiter="\t"):
            offset, size = file_slice(int(row["file_id"]))
            add(int(row["handle"]), offset, size, row["path"])
    for index, expected_name in enumerate(source_names):
        mounted, heap, first, last, name_ptr, path_ptr = struct.unpack_from(
            "<IIHHII", arm9, table - ram_base + index * 20)
        name, path = cstring(name_ptr), cstring(path_ptr).lstrip("/")
        expected_path = "ARCHIVE/" + ("arc0" if expected_name == "ar0" else expected_name) + ".narc"
        if mounted or heap or name != expected_name or path != expected_path or first != 0x8000 + index * 0x400:
            raise ValueError(f"Regional archive table shape differs at entry {index}")
        file_id = by_path[path]
        archive = bytes(rom.files[file_id])
        archive_begin, archive_size = file_slice(file_id)
        parsed = ndspy.narc.NARC(archive)
        if last not in (0, first + len(parsed.files)) or len(parsed.files) > 0x400:
            raise ValueError("Archive handle range differs from source contract")
        magic, bom, version, file_size, header_size, blocks = struct.unpack_from("<4sHHIHH", archive)
        if magic != b"NARC" or file_size != len(archive) or header_size < 16:
            raise ValueError("Invalid NARC container header")
        sections, cursor = {}, header_size
        for _ in range(blocks):
            tag, length = struct.unpack_from("<4sI", archive, cursor)
            if length < 8 or cursor + length > len(archive) or tag in sections:
                raise ValueError("Invalid NARC section bounds")
            sections[tag] = (cursor, length)
            cursor += length
        fat_start, fat_size = sections[b"BTAF"]
        image_start, image_size = sections[b"GMIF"]
        count = struct.unpack_from("<H", archive, fat_start + 8)[0]
        if count != len(parsed.files) or 12 + count * 8 > fat_size:
            raise ValueError("NARC FAT disagrees with independent parser")
        for member in range(count):
            begin, end = struct.unpack_from("<II", archive, fat_start + 12 + member * 8)
            if not 0 <= begin <= end <= image_size - 8:
                raise ValueError("NARC member exceeds image section")
            relative = image_start + 8 + begin
            if archive[relative:relative + end - begin] != bytes(parsed.files[member]):
                raise ValueError("NARC member disagrees with independent parser")
            add(first + member, archive_begin + relative, end - begin, f"{path}#{member}")
        archives.append({"name": name, "path": path, "first_handle": first,
                         "end_handle": first + count, "members": count,
                         "sha256": hashlib.sha256(archive).hexdigest()})
    with (build / "native-assets.tsv").open("w", encoding="utf-8", newline="") as stream:
        stream.write("# ASMC SHA256 " + ROM_SHA256 + "\n")
        writer = csv.DictWriter(stream, fieldnames=["handle", "rom_offset", "stored_bytes", "decoded_bytes", "lz77", "crc32", "path"],
                                delimiter="\t", lineterminator="\n")
        writer.writeheader()
        writer.writerows(entries[handle] for handle in sorted(entries))
    report = {"rom_sha256": ROM_SHA256, "archive_table_address": hex(table),
              "archive_table_structurally_validated": True, "source_handles": 2058,
              "total_handles": len(entries), "archives": archives}
    (build / "native-assets.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    primary = entries[0x980e]
    secondary = entries[0x980d]
    font_data = blob[secondary["rom_offset"]:secondary["rom_offset"] + secondary["stored_bytes"]]
    font_expanded = ndspy.lz10.decompress(font_data)
    (build / "font-expected.h").write_text(
        f"constexpr unsigned primaryFontBytes = {primary['decoded_bytes']};\n"
        f"constexpr unsigned primaryFontCrc = {primary['crc32']}u;\n"
        f"constexpr unsigned secondaryFontBytes = {len(font_expanded)};\n"
        f"constexpr unsigned secondaryFontCrc = {zlib.crc32(font_expanded)}u;\n", encoding="utf-8")
    print(json.dumps({key: value for key, value in report.items() if key != "archives"}))


if __name__ == "__main__":
    main()
