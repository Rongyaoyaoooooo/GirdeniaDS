"""Import bounded ASMC ARM9 data and relocate pointer fields to native symbols.

An address candidate alone never authorizes an import. Accepted spans need a
matching adjacent boundary, an independently checked fixed schema, or one of
the previously validated startup blobs. Each original relocation is checked
against the Chinese pointer before a native relocation is emitted.
"""
import argparse
from collections import defaultdict
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import sys
from guest_symbols import native_game_name
from prepare_boot_data import ROOT, ROM_SHA256, SPANS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("--inventory", type=Path, default=ROOT / "android64/build/ilp32/full-native-compile.json")
    args = parser.parse_args()
    blob = args.rom.read_bytes()
    if hashlib.sha256(blob).hexdigest() != ROM_SHA256:
        raise ValueError("Wrong regional cartridge")
    sys.path.insert(0, str(ROOT.parent / "ndspy"))
    import ndspy.rom
    import ndspy.codeCompression
    rom = ndspy.rom.NintendoDSRom(blob)
    data = ndspy.codeCompression.decompress(rom.arm9)
    base = rom.arm9RamAddress
    build = ROOT / "android64/build/ilp32"
    mapped = json.loads((build / "ique-arm9-map-exploratory.json").read_text(encoding="utf-8"))
    candidates = {int(row["eu_address"], 16): int(row["candidates"][0]["ique_address"], 16)
                  for row in mapped["symbols"] if not row["conflicting"]}
    symbols, names, kinds, sizes = defaultdict(list), {}, {}, {}
    for line in (ROOT / "decomp/config/arm9/symbols.txt").read_text().splitlines():
        match = re.match(r'(\S+) kind:(\w+)(?:\([^)]*\))? addr:(0x[\da-f]+)', line)
        if match:
            address = int(match[3], 16)
            symbols[address].append(match[1]); names[match[1]] = address; kinds[address] = match[2]
    addresses = sorted(symbols)
    following = {address: addresses[i + 1] for i, address in enumerate(addresses[:-1])}
    inventory = json.loads(args.inventory.read_text(encoding="utf-8"))
    definitions = {name for row in inventory["results"] if row["compiled"] for name in row["defined_symbols"]}
    camera_methods = {name for row in inventory["results"] if row["compiled"]
                      and Path(row["source"]).name == "d_camera.cpp" for name in row["defined_symbols"]}
    relocations = {}
    for line in (ROOT / "decomp/config/arm9/relocs.txt").read_text().splitlines():
        match = re.match(r'from:(0x[\da-f]+) kind:(\w+) to:(0x[\da-f]+) module:(\w+)', line)
        if match:
            relocations[int(match[1], 16)] = (int(match[3], 16), match[4], match[2])
    def target_expression(target):
        entries = symbols.get(target, [])
        native = [native_game_name(name) for name in entries if native_game_name(name) in definitions]
        vtables = [name for name in native if "_ZTV" in name]
        if vtables:
            return vtables[0] + " + 8"
        if native:
            return native[0]
        if not entries:
            return None
        return native_game_name(next((name for name in entries if not name.startswith("data_")), entries[0]))
    aliases, accepted, rejected, assembly = [], [], [], []
    known_blobs = {names[symbol]: (size, chinese) for symbol, chinese, size, _ in SPANS}
    scalar_limits = {"data_0208ee44": (0, 4), "sIsDispOn": (0, 1), "gNextSceneId": (0, 0x187),
                     "data_02092660": (0, 1), "data_02099e70": (0, 1), "GXi_DmaId": (-1, 3),
                     "data_02099f24": (0, 5)}
    # Both the cartridge and the native arm64_32 frontend use the ARM
    # two-word member-pointer ABI, verified by pmf_layout.cpp. Check virtual
    # offsets against fBase_c.h, rather than treating these numbers as data.
    virtual_pmfs = dict(zip(range(0x02099e74, 0x02099ed4, 8),
                            (40, 16, 20, 12, 8, 44, 24, 28, 32, 0, 4, 36)))
    virtual_anchor = candidates.get(0x02099ebc)
    if virtual_anchor:
        start = virtual_anchor - (0x02099ebc - 0x02099e74)
        if all(struct.unpack_from("<II", data, start + eu - 0x02099e74 - base) == (slot, 1)
               for eu, slot in virtual_pmfs.items()):
            candidates.update({eu: start + eu - 0x02099e74 for eu in virtual_pmfs})
    # The camera script's three-component fx32 vector is sandwiched between
    # two separately mapped 12-byte RTTI descriptors. It has no pointer fields.
    view_type, camera_type = candidates.get(0x02086ecc), candidates.get(0x02086ee4)
    camera_offset = None
    if view_type and camera_type == view_type + 24 and struct.unpack_from(
            "<iii", data, view_type + 12 - base) == (600 << 12, 0, -400 << 12):
        camera_offset = view_type + 12
        if candidates.get(0x02086ed8, camera_offset) != camera_offset:
            raise ValueError("Conflicting camera cutscene offset")
    last_emitted_end = None
    for address in addresses:
        if kinds[address] != "data":
            continue
        entries = symbols[address]
        native = [native_game_name(name) for name in entries if native_game_name(name) in definitions]
        if native:
            for name in entries:
                if native_game_name(name) == name and native_game_name(name) not in definitions:
                    expression = target_expression(address)
                    aliases.append(f"PROVIDE_HIDDEN({name} = {expression});")
            continue
        chinese = camera_offset if address == 0x02086ed8 else candidates.get(address)
        if chinese is None:
            continue
        size = following.get(address, address) - address
        rule = None
        if address == 0x02075998:
            # LoadOrUnloadObjectOverlays indexes one byte per bank per level.
            # Confirm the two adjacent u32 tables and every selector before use.
            start = chinese - base
            if (candidates.get(0x020758c8) != chinese - 52 * 4 or
                    candidates.get(0x02075804) != chinese - (52 + 49) * 4 or
                    size != 52 * 7 or struct.unpack_from("<52I", data, start - 208) != tuple(range(8, 60))):
                raise ValueError("Unexpected ASMC level tables")
            banks = struct.unpack_from("<49I", data, start - 404)
            for i, selector in enumerate(data[start:start+size]):
                if selector and (selector >= 7 or not 60 <= banks[i % 7 * 7 + selector] <= 101):
                    raise ValueError(f"Invalid object bank at level {i // 7}, bank {i % 7}")
            rule = "validated-level-object-bank-selectors"
        elif address in virtual_pmfs:
            size = 8
            if struct.unpack_from("<II", data, chinese - base) == (virtual_pmfs[address], 1):
                rule = "validated-arm-virtual-member-pointer"
        elif "__ptmf_null" in entries:
            size = 8
            if data[chinese - base:chinese - base + 8] == bytes(8):
                rule = "validated-null-member-pointer"
        elif (0x02086bc0 <= address <= 0x02086e40 or address in (0x02099f48, 0x02099f50, 0x02099f60, 0x02099f68, 0x02099f70)) and address in relocations:
            relocation = relocations[address]
            if kinds.get(relocation[0]) == "function" and struct.unpack_from("<I", data, chinese - base + 4)[0] == 0:
                size = 8
                rule = "validated-arm-nonvirtual-member-pointer"
        if rule is None and address in known_blobs:
            size, expected = known_blobs[address]
            if chinese != expected:
                raise ValueError("Startup blob address conflicts with independent mapping")
            rule = "validated-startup-blob"
        elif any(name.startswith("_ZTS") for name in entries):
            name = next(name for name in entries if name.startswith("_ZTS"))
            expected = name[4:].encode("ascii") + b"\0"
            size = len(expected)
            if data[chinese - base:chinese - base + size] == expected:
                rule = "exact-rtti-name"
        elif "FX_SinCosTable_" in entries:
            size = 4096 * 4
            values = struct.unpack_from("<8192h", data, chinese - base)
            if all(abs(values[2 * i] - round(4096 * math.sin(i * math.tau / 4096))) <= 1
                   and abs(values[2 * i + 1] - round(4096 * math.cos(i * math.tau / 4096))) <= 1
                   for i in range(4096)):
                rule = "independent-trigonometric-table"
        elif "gArctanTable" in entries:
            size = 0x401 * 2
            values = struct.unpack_from("<1025H", data, chinese - base)
            if all(abs(values[i] - round(math.atan(i / 1024) * 32768 / math.pi)) <= 1 for i in range(1025)):
                rule = "independent-arctangent-table"
        elif any(name in scalar_limits for name in entries):
            size = 4
            name = next(name for name in entries if name in scalar_limits)
            value = struct.unpack_from("<i", data, chinese - base)[0]
            low, high = scalar_limits[name]
            if low <= value <= high:
                rule = "fixed-scalar-contract:" + name
        if rule is None and size > 0 and candidates.get(following.get(address)) == chinese + size:
            rule = "independent-adjacent-boundaries"
        if rule is None or not 0 < size <= 0x20000 or not base <= chinese <= base + len(data) - size:
            continue
        payload = data[chinese - base:chinese - base + size]
        pointer_fields, failure = {}, None
        for source, (target, module, kind) in relocations.items():
            # These byte streams/numeric tables have been independently
            # validated in full. Relocation scanners can mistake their numeric
            # words for addresses; they contain no actual pointer fields.
            if rule in {"validated-startup-blob", "independent-trigonometric-table", "independent-arctangent-table", "exact-rtti-name", "validated-level-object-bank-selectors"}:
                break
            if not address <= source < address + size:
                continue
            offset = source - address
            if module != "main" or kind != "load" or offset % 4 or offset + 4 > size:
                failure = "non-main or unaligned relocation"; break
            observed = struct.unpack_from("<I", payload, offset)[0]
            expected = candidates.get(target, target if target < base else None)
            # Some camera callbacks have no independently traversed call edge.
            # A mapped member pointer still identifies them when both regional
            # targets match exactly and the camera unit exports the typed method.
            if (expected is None and offset == 0 and 0x02086bc0 <= address <= 0x02086e40
                    and rule == "validated-arm-nonvirtual-member-pointer"
                    and observed == target and target_expression(target) in camera_methods
                    and "9dCamera_c" in target_expression(target)):
                expected = target
                rule = "validated-identical-camera-member-target"
            normalized = observed & ~1 if kinds.get(target) == "function" else observed
            if expected is None or normalized != expected:
                failure = f"unconfirmed pointer at +0x{offset:x} to 0x{target:x}"; break
            expression = target_expression(target)
            if expression is None:
                failure = f"unnamed relocation target 0x{target:x}"; break
            pointer_fields[offset] = expression
        if failure:
            rejected.append({"symbols": entries, "eu_address": hex(address), "reason": failure}); continue
        if 0x02099f28 <= address < 0x02099f78 and rule != "validated-arm-nonvirtual-member-pointer":
            rejected.append({"symbols": entries, "reason": "member-pointer ABI requires typed initializer"}); continue
        # Interior halfword labels must stay inside their original array. A
        # separate 4-byte alignment between the first two u16 GX table fields
        # changes the 6-byte stride and turns VRAM destinations into garbage.
        contiguous = last_emitted_end == chinese
        if not contiguous:
            assembly += [f'.section .data.sm64ds_import_{address:08x},"aw",@progbits', ".p2align 2"]
        for name in entries:
            name = native_game_name(name)
            assembly += [f".global {name}", f".hidden {name}", f".type {name},%object", name + ":"]
        offset = 0
        while offset < size:
            if offset in pointer_fields:
                assembly.append(".word " + pointer_fields[offset]); offset += 4
            else:
                end = min([p for p in pointer_fields if p > offset] + [size, offset + 24])
                assembly.append(".byte " + ",".join(str(value) for value in payload[offset:end])); offset = end
        accepted.append({"symbols": entries, "eu_address": hex(address), "ique_address": hex(chinese),
                         "bytes": size, "validation": rule, "relocated_pointers": pointer_fields,
                         "contiguous_with_previous": contiguous,
                         "sha256": hashlib.sha256(payload).hexdigest()})
        last_emitted_end = chinese + size
    assembly.append('.section .note.GNU-stack,"",%progbits')
    (build / "imported-data.S").write_text("\n".join(assembly) + "\n", encoding="utf-8")
    (build / "native-data-aliases.ld").write_text("\n".join(aliases) + "\n", encoding="utf-8")
    report = {"rom_sha256": ROM_SHA256, "accepted": accepted, "rejected": rejected,
              "native_aliases": aliases, "scope": "validated ARM9 spans; not a complete startup image"}
    (build / "imported-data.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"accepted_spans": len(accepted), "bytes": sum(row["bytes"] for row in accepted),
                      "rejected_spans": len(rejected), "native_aliases": len(aliases)}))


if __name__ == "__main__":
    main()
