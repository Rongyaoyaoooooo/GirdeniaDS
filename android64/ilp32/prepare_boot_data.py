"""Extract validated ASMC startup graphics into a private, ignored build output.

The four symbols have been localized individually in the owned Chinese ROM.
Their address delta is NOT a mapping rule for other ARM9 or overlay data.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import sys

ROOT = Path(__file__).resolve().parents[2]
ROM_SHA256 = "55f60590bb25add692b9865178f8da0a58b5810d36afcce84165ca26295c1319"
SPANS = [
    ("data_020914e0", 0x0209CAAC, 0x40, None),
    ("data_02091570", 0x0209CB3C, 0x168, 0x800),
    ("data_020916d8", 0x0209CCA4, 0x1EC, 0x800),
    ("data_020918c4", 0x0209CE90, 0x84C, 0x2000),
]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("--output", type=Path, default=ROOT / "android64/build/ique-boot")
    args = parser.parse_args()
    blob = args.rom.read_bytes()
    if hashlib.sha256(blob).hexdigest() != ROM_SHA256:
        raise ValueError("This startup mapping is verified only for the local ASMC revision 0 dump")
    sys.path.insert(0, str(ROOT.parent / "ndspy"))
    import ndspy.rom
    import ndspy.codeCompression
    import ndspy.lz10
    rom = ndspy.rom.NintendoDSRom(blob)
    arm9 = ndspy.codeCompression.decompress(rom.arm9)
    base = rom.arm9RamAddress
    if arm9[0x0209CA88 - base:0x0209CA88 - base + 11] != b"9dScBoot_c\0":
        raise ValueError("Chinese startup RTTI anchor differs")
    entries = []
    payloads = {}
    for symbol, address, size, expanded in SPANS:
        payload = arm9[address - base:address - base + size]
        if len(payload) != size:
            raise ValueError("Startup span falls outside ARM9")
        if expanded is not None:
            header_size = struct.unpack_from("<I", payload)[0] >> 8
            if payload[0] != 0x10 or header_size != expanded:
                raise ValueError(f"LZ header differs for {symbol}")
            unpacked = ndspy.lz10.decompress(payload)
            if len(unpacked) != expanded:
                raise ValueError(f"Decompression size differs for {symbol}")
            payloads[symbol + ".raw"] = unpacked
        payloads[symbol + ".bin"] = payload
        entries.append({"symbol": symbol, "ique_address": hex(address), "bytes": size,
                        "expanded_bytes": expanded,
                        "sha256": hashlib.sha256(payload).hexdigest()})
    args.output.mkdir(parents=True, exist_ok=True)
    for name, data in payloads.items():
        (args.output / name).write_bytes(data)
    report = {"rom_sha256": ROM_SHA256, "game_code": "ASMC", "entries": entries}
    (args.output / "boot-data.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
