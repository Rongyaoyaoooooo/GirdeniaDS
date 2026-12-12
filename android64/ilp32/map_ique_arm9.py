"""Find ASMC ARM9 address candidates from RTTI and relocation constraints.

This is an analysis artifact, not an automatic ROM-data import. Differences in
regional code can invalidate equal-offset relocation walks. Conflicting and
single-reference candidates remain explicit and must not be used as validated
runtime addresses. No global address bias is assumed.
"""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
from prepare_boot_data import ROM_SHA256, ROOT, SPANS


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    parser.add_argument("--explore-single-reference", action="store_true",
                        help="also walk provisional single-reference candidates; never imports data")
    args = parser.parse_args()
    blob = args.rom.read_bytes()
    if hashlib.sha256(blob).hexdigest() != ROM_SHA256:
        raise ValueError("This analysis requires the verified local ASMC cartridge")
    sys.path.insert(0, str(ROOT.parent / "ndspy"))
    import ndspy.rom
    import ndspy.codeCompression
    rom = ndspy.rom.NintendoDSRom(blob)
    data = ndspy.codeCompression.decompress(rom.arm9)
    base = rom.arm9RamAddress
    end = base + len(data)
    def word(address):
        if not base <= address <= end - 4:
            raise ValueError("Address outside decompressed Chinese ARM9")
        return struct.unpack_from("<I", data, address - base)[0]
    pointers = defaultdict(list)
    for offset in range(0, len(data) - 3, 4):
        pointers[word(base + offset)].append(base + offset)
    symbols, names = {}, {}
    for line in (ROOT / "decomp/config/arm9/symbols.txt").read_text().splitlines():
        match = re.match(r'(\S+) kind:(\w+)(?:\(([^)]*)\))? addr:(0x[\da-f]+)', line)
        if not match:
            continue
        name, kind, attrs, address = match[1], match[2], match[3] or "", int(match[4], 16)
        size = re.search(r'size=(0x[\da-f]+)', attrs)
        entry = {"name": name, "kind": kind, "address": address,
                 "size": int(size[1], 16) if size else 0, "thumb": "thumb" in attrs}
        symbols[address] = entry
        names[name] = entry
    relocations = {}
    for line in (ROOT / "decomp/config/arm9/relocs.txt").read_text().splitlines():
        match = re.match(r'from:(0x[\da-f]+) kind:(\w+) to:(0x[\da-f]+) module:(\w+)', line)
        if match:
            relocations[int(match[1], 16)] = (match[2], int(match[3], 16), match[4])
    addresses = sorted(symbols)
    span = {address: addresses[i + 1] - address for i, address in enumerate(addresses[:-1])}
    evidence = defaultdict(lambda: defaultdict(set))
    def propose(eu, chinese, proof):
        evidence[eu][chinese].add(proof)
    for symbol, chinese, size, expanded in SPANS:
        propose(names[symbol]["address"], chinese, "validated-startup-resource")
    if "_start" in names:
        propose(names["_start"]["address"], rom.arm9EntryAddress, "cartridge-entry")
    classes, ambiguous = [], []
    for name, table in sorted(names.items()):
        if not name.startswith("_ZTV"):
            continue
        suffix = name[4:]
        ti, ts = names.get("_ZTI" + suffix), names.get("_ZTS" + suffix)
        header = relocations.get(table["address"] - 4)
        size = span.get(table["address"], 0)
        if not ti or not ts or not header or header[1] != ti["address"] or not 8 <= size <= 512 or size % 4:
            continue
        name_refs = [source - ti["address"] for source, rel in relocations.items()
                     if ti["address"] <= source < ti["address"] + 16 and rel[1] == ts["address"]]
        if len(name_refs) != 1:
            continue
        needle = suffix.encode("ascii") + b"\0"
        occurrences, start = [], 0
        while True:
            found = data.find(needle, start)
            if found < 0:
                break
            occurrences.append(base + found)
            start = found + len(needle)
        candidates = []
        for chinese_name in occurrences:
            for name_pointer in pointers[chinese_name]:
                chinese_ti = name_pointer - name_refs[0]
                for ti_pointer in pointers[chinese_ti]:
                    chinese_table = ti_pointer + 4
                    if chinese_table + size > end:
                        continue
                    valid, methods = True, []
                    for offset in range(0, size, 4):
                        relocation = relocations.get(table["address"] + offset)
                        value = word(chinese_table + offset)
                        if relocation:
                            target = symbols.get(relocation[1])
                            if relocation[2] != "main" or not target or target["kind"] != "function":
                                valid = False; break
                            if not base <= (value & ~1) < end:
                                valid = False; break
                            methods.append((target["address"], value & ~1))
                        elif value != 0:
                            valid = False; break
                    if valid and len(methods) >= 2:
                        candidates.append((chinese_name, chinese_ti, chinese_table, methods))
        if len(candidates) != 1:
            if candidates:
                ambiguous.append({"class": suffix, "candidate_tables": [hex(c[2]) for c in candidates]})
            continue
        chinese_name, chinese_ti, chinese_table, methods = candidates[0]
        propose(ts["address"], chinese_name, "rtti-name:" + suffix)
        propose(ti["address"], chinese_ti, "rtti-record:" + suffix)
        propose(table["address"], chinese_table, "rtti-vtable:" + suffix)
        for eu, chinese in methods:
            propose(eu, chinese, "vtable-slot:" + suffix)
        classes.append({"class": suffix, "eu_vtable": hex(table["address"]),
                        "ique_vtable": hex(chinese_table), "method_slots": len(methods)})
    # The boot profile is immediately before the validated boot class name.
    # Record it as a separate candidate instead of applying its bias elsewhere.
    if "g_profile_BOOT" in names:
        factory = word(0x0209CA74)
        if not base <= factory < end or factory & 3:
            raise ValueError("Chinese BOOT factory field is not an ARM9 code address")
        propose(names["g_profile_BOOT"]["address"], 0x0209CA74, "validated-boot-profile-neighborhood")
        propose(names["_Z19dScBoot_c_classInitv"]["address"], factory, "boot-profile-factory")
    rejected, visited = [], set()
    for iteration in range(16):
        current = {eu: next(iter(rows)) for eu, rows in evidence.items() if len(rows) == 1 and
                   (args.explore_single_reference or len(next(iter(rows.values()))) >= 2 or
                    any(p.startswith(("vtable-slot:", "boot-profile-", "validated-", "cartridge-", "initializer-slot:"))
                        for p in next(iter(rows.values()))))}
        pending = [(eu, chinese) for eu, chinese in current.items()
                   if eu not in visited and symbols.get(eu, {}).get("kind") == "function"]
        if not pending:
            break
        initializer = names.get("__call_static_initializers")
        if initializer and initializer["address"] in current:
            chinese_function = current[initializer["address"]]
            # The SDK entry's linker literal names the constructor vector.
            # Validate the complete vector and its terminator before using it.
            table = word(chinese_function + 0x34)
            eu_table = 0x02086b60
            eu_slots = [relocations.get(eu_table + i * 4) for i in range(23)]
            if base <= table <= end - 24 * 4 and all(eu_slots) and word(table + 23 * 4) == 0:
                values = [word(table + i * 4) for i in range(23)]
                if all(base <= value < end and value % 4 == 0 for value in values):
                    propose(eu_table, table, "validated-initializer-vector")
                    for index, (relocation, value) in enumerate(zip(eu_slots, values)):
                        propose(relocation[1], value, "initializer-slot:" + str(index))
                    if word(table - 8) == word(table - 4) == 0:
                        propose(0x02086b58, table - 8, "validated-null-member-pointer")
        # The camera initializer independently locates these eight-byte
        # nonvirtual member constants. Validate their complete {code, adj}
        # schema before using their code pointers as additional anchors.
        camera = (ROOT / "decomp/src/engine/view/d_camera.cpp").read_text()
        pmf_names = set(re.findall(r"data_([0-9a-f]{8})", camera[camera.index("extern CamPmf data_02086d28"):]))
        pmf_names.update(("02099f48", "02099f50", "02099f60", "02099f68", "02099f70"))
        for spelling in pmf_names:
            address = int(spelling, 16)
            relocation = relocations.get(address)
            chinese = current.get(address)
            if (chinese is not None and relocation and relocation[0] == "load"
                    and relocation[2] == "main" and symbols.get(relocation[1], {}).get("kind") == "function"
                    and word(chinese + 4) == 0 and base <= word(chinese) < end and word(chinese) % 4 == 0):
                propose(relocation[1], word(chinese), "validated-member-constant:" + hex(address))
        for eu, chinese in pending:
            visited.add(eu)
            function = symbols[eu]
            if function["thumb"] or chinese + function["size"] > end:
                continue
            proposals, failure = [], None
            for source, (kind, target, module) in relocations.items():
                if not eu <= source < eu + function["size"] or module != "main":
                    continue
                at = chinese + source - eu
                instruction = word(at)
                if kind == "arm_call":
                    if instruction & 0x0e000000 != 0x0a000000:
                        failure = "ARM branch opcode mismatch"; break
                    immediate = (instruction & 0xffffff) << 2
                    if immediate & 0x02000000:
                        immediate -= 0x04000000
                    value = at + 8 + immediate
                    if instruction >> 28 == 15: # ARM BLX immediate's halfword bit
                        value += ((instruction >> 24) & 1) << 1
                elif kind == "load":
                    value = instruction
                    if target in symbols and symbols[target]["kind"] == "function":
                        value &= ~1
                else:
                    failure = "unsupported relocation kind " + kind; break
                if target < base:
                    if value != target:
                        failure = "absolute linker constant differs"; break
                elif not base <= value < 0x02400000:
                    failure = "relocated address outside ARM9 RAM"; break
                if target in current and current[target] != value:
                    failure = "address conflicts with an independent anchor"; break
                proposals.append((target, value))
            if failure:
                rejected.append({"function": function["name"], "ique_address": hex(chinese), "reason": failure})
                continue
            for target, value in proposals:
                propose(target, value, "relocation-walk:" + function["name"])
    result = []
    for eu, rows in sorted(evidence.items()):
        entry = symbols.get(eu, {})
        result.append({"eu_address": hex(eu), "symbol": entry.get("name"), "kind": entry.get("kind"),
                       "candidates": [{"ique_address": hex(chinese), "evidence": sorted(proofs)}
                                      for chinese, proofs in sorted(rows.items())],
                       "conflicting": len(rows) != 1})
    output = ROOT / ("android64/build/ilp32/ique-arm9-map"
                     + ("-exploratory" if args.explore_single_reference else "") + ".json")
    report = {"rom_sha256": ROM_SHA256, "runtime_import_allowed": False,
              "single_reference_exploration": args.explore_single_reference,
              "classes": classes, "ambiguous_classes": ambiguous, "symbols": result,
              "rejected_function_walks": rejected}
    output.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"rtti_classes": len(classes), "address_candidates": len(result),
                      "conflicting_addresses": sum(row["conflicting"] for row in result),
                      "rejected_function_walks": len(rejected), "runtime_import_allowed": False}))


if __name__ == "__main__":
    main()
