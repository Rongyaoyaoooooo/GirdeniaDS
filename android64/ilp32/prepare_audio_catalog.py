"""Validate the user's ASMC SDAT; emit metadata for an explicitly silent device.

This never bundles sound data or turns a playback failure into a success. The
native host must read the same complete SDAT and match its CRC before metadata
operations become available. ndspy independently parses the sound archive too.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys
import zlib
from prepare_boot_data import ROOT, ROM_SHA256


def prepare(path):
    rom_bytes = path.read_bytes()
    if hashlib.sha256(rom_bytes).hexdigest() != ROM_SHA256:
        raise ValueError("The audio catalog requires the validated ASMC cartridge")
    sys.path.insert(0, str(ROOT.parent / "ndspy"))
    import ndspy.rom
    import ndspy.soundArchive
    rom = ndspy.rom.NintendoDSRom(rom_bytes)
    file_id = rom.filenames.idOf("data/sound_data.sdat")
    if file_id is None:
        raise ValueError("SDAT is absent")
    fat, fat_size = struct.unpack_from("<II", rom_bytes, 0x48)
    if file_id >= fat_size // 8:
        raise ValueError("SDAT FAT index out of range")
    start, end = struct.unpack_from("<II", rom_bytes, fat + 8 * file_id)
    data = rom_bytes[start:end]
    if not 0 <= start < end <= len(rom_bytes) or data != rom.files[file_id]:
        raise ValueError("SDAT raw FAT disagrees with independently mounted file")

    def read(fmt, offset, low=0, high=None):
        if high is None:
            high = len(data)
        if not low <= offset <= high - struct.calcsize(fmt):
            raise ValueError(f"SDAT read outside validated block: {offset:x}")
        return struct.unpack_from(fmt, data, offset)

    magic, bom, version, size, header, blocks = read("<4sHHIHH", 0)
    if (magic, bom, version, size, header, blocks) != (b"SDAT", 0xfeff, 0x100, len(data), 0x40, 4):
        raise ValueError("Unexpected SDAT header")
    offsets = read("<8I", 0x10)
    sections = []
    for index, tag in enumerate((b"SYMB", b"INFO", b"FAT ", b"FILE")):
        offset, length = offsets[index * 2:index * 2 + 2]
        if not offset and not length and index == 0:
            sections.append((0, 0)); continue
        observed_tag, observed_length = read("<4sI", offset)
        # Nintendo's SYMB header includes its 4-byte padding while the outer
        # SDAT directory excludes it. Other block lengths must match exactly.
        if index == 0 and observed_length == ((length + 3) & ~3):
            if any(data[offset + length:offset + observed_length]):
                raise ValueError("Nonzero SYMB padding")
            length = observed_length
        if observed_tag != tag or observed_length != length or length < 8 or offset + length > len(data):
            raise ValueError(f"Invalid {tag!r} block")
        sections.append((offset, length))
    info, info_size = sections[1]
    fat, fat_size = sections[2]
    files_offset, files_size = sections[3]
    file_count, = read("<I", fat + 8, fat, fat + fat_size)
    files = []
    for index in range(file_count):
        offset, length, reserved0, reserved1 = read("<4I", fat + 12 + index * 16, fat, fat + fat_size)
        if reserved0 or reserved1 or not files_offset + 8 <= offset <= files_offset + files_size - length:
            raise ValueError("Invalid SDAT resource range")
        if length < 16:
            raise ValueError("Short SDAT resource")
        files.append((offset, length))

    tables = []
    for relative in read("<8I", info + 8, info, info + info_size):
        if relative == 0:
            tables.append([]); continue
        count, = read("<I", info + relative, info, info + info_size)
        pointers = read(f"<{count}I", info + relative + 4, info, info + info_size)
        tables.append([info + value if value else None for value in pointers])

    def resource(part, index, expected):
        if not 0 <= index < len(tables[part]) or tables[part][index] is None:
            raise ValueError(f"Absent INFO resource {part}:{index}")
        resource_id, = read("<I", tables[part][index], info, info + info_size)
        if not 0 <= resource_id < len(files):
            raise ValueError("INFO resource references missing FAT entry")
        offset, length = files[resource_id]
        if data[offset:offset + 4] != expected:
            raise ValueError("INFO/FAT resource type disagrees")
        return resource_id

    for part, tag in ((0, b"SSEQ"), (1, b"SSAR"), (2, b"SBNK"), (3, b"SWAR"), (7, b"STRM")):
        for index, pointer in enumerate(tables[part]):
            if pointer is not None:
                resource(part, index, tag)
    for pointer in tables[0]:
        if pointer is not None:
            bank, = read("<H", pointer + 4, info, info + info_size)
            resource(2, bank, b"SBNK")
    sequence_archive_entries = 0
    unavailable_default_banks = []
    for index, pointer in enumerate(tables[1]):
        if pointer is None:
            continue
        file_index = resource(1, index, b"SSAR")
        offset, length = files[file_index]
        tag, block_size, event_offset, count = read("<4sIII", offset + 16, offset, offset + length)
        declared_length, = read("<I", offset + 8, offset, offset + length)
        if tag != b"DATA" or not 32 + count * 12 <= event_offset <= declared_length <= length:
            raise ValueError("Invalid sequence archive table")
        if block_size + 16 != declared_length:
            raise ValueError("Sequence archive block length mismatch")
        for member in range(count):
            event, bank = read("<iH", offset + 32 + member * 12, offset, offset + event_offset)
            if event == -1:
                continue
            if not 0 <= event < declared_length - event_offset:
                raise ValueError("Sequence archive event pointer outside data")
            if bank >= len(tables[2]):
                raise ValueError("Sequence archive bank ID out of range")
            if tables[2][bank] is None:
                # A sequence-archive start can override the default bank
                # (func_02051e60). Preserve absent defaults as absent: the
                # silent backend cannot claim these entries are playable.
                unavailable_default_banks.append({"archive": index, "entry": member, "bank": bank})
            else:
                resource(2, bank, b"SBNK")
            sequence_archive_entries += 1
    banks = []
    for index, pointer in enumerate(tables[2]):
        if pointer is None:
            banks.append(None); continue
        waves = read("<4H", pointer + 4, info, info + info_size)
        for wave in waves:
            if wave != 0xffff:
                resource(3, wave, b"SWAR")
        banks.append({"id": index, "file_id": resource(2, index, b"SBNK"), "waves": list(waves)})
    groups = []
    kinds = ((0, b"SSEQ"), (2, b"SBNK"), (3, b"SWAR"), (1, b"SSAR"))
    for index, pointer in enumerate(tables[5]):
        if pointer is None:
            groups.append(None); continue
        count, = read("<I", pointer, info, info + info_size)
        entries = []
        for member in range(count):
            kind, flags, padding, resource_id = read("<BBHI", pointer + 4 + member * 8, info, info + info_size)
            if kind > 3 or flags & ~15 or padding:
                raise ValueError("Invalid SDAT group entry")
            part, tag = kinds[kind]
            actual_file = resource(part, resource_id, tag)
            entries.append({"kind": kind, "flags": flags, "id": resource_id, "file_id": actual_file})
        groups.append({"id": index, "entries": entries})

    independent = ndspy.soundArchive.SDAT(data)
    if len(independent.groups) != len(groups) or len(independent.banks) != len(banks):
        raise ValueError("Independent SDAT catalog counts disagree")
    for index, (_, entries) in enumerate(independent.groups):
        expected = groups[index]
        actual = [tuple(map(int, entry.save())) for entry in entries] if entries is not None else None
        ours = [(entry["kind"], entry["flags"], entry["id"]) for entry in expected["entries"]] if expected else None
        if actual != ours:
            raise ValueError("Independent SDAT group parse disagrees")
    result = {"rom_sha256": ROM_SHA256, "sdat_sha256": hashlib.sha256(data).hexdigest(),
              "rom_offset": start, "bytes": len(data), "crc32": zlib.crc32(data),
              "file_count": file_count, "info_counts": [len(table) for table in tables],
              "sequence_archive_entries_checked": sequence_archive_entries,
              "sequence_archive_unavailable_default_banks": unavailable_default_banks,
              "groups": groups, "banks": banks, "audible_output": False,
              "mode": "verified-metadata-silent-device"}
    build = ROOT / "android64/build/ilp32"
    (build / "audio-catalog.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    header = ["// Generated locally from the user's validated ASMC cartridge.", "#pragma once",
              f"static constexpr unsigned audioRomOffset = {start}u;",
              f"static constexpr unsigned audioBytes = {len(data)}u;",
              f"static constexpr unsigned audioCrc = {zlib.crc32(data)}u;",
              f"static constexpr unsigned audioFileCount = {file_count}u;",
              "static constexpr unsigned audioGroupEntries[] = {" + ",".join(str(len(row["entries"])) if row else "0xffffffffu" for row in groups) + "};",
              "static constexpr unsigned char audioBanks[] = {" + ",".join("1" if row else "0" for row in banks) + "};"]
    (build / "audio-catalog.h").write_text("\n".join(header) + "\n", encoding="utf-8")
    print(json.dumps({key: result[key] for key in ("bytes", "file_count", "info_counts", "sdat_sha256", "audible_output")}))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    prepare(parser.parse_args().rom)
