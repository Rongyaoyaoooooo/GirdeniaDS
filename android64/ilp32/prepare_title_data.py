"""Audit and map the real overlay-7 title program; fail closed on unknown data.

Function/data address candidates from an ARM relocation walk are analysis only.
The generated data object contains only independently bounded, schema-checked
records. The title overlay remains unavailable until every retained initialized
record and its transitive pointers have a reviewed schema.
"""
import argparse
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import re
import struct
import sys
from prepare_boot_data import ROOT, ROM_SHA256
from source_layout import load_layout
from guest_symbols import native_game_name


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    args = parser.parse_args()
    raw = args.rom.read_bytes()
    if hashlib.sha256(raw).hexdigest() != ROM_SHA256:
        raise ValueError("Wrong ROM revision")
    sys.path.insert(0, str(ROOT.parent / "ndspy"))
    import ndspy.rom
    import ndspy.codeCompression
    rom = ndspy.rom.NintendoDSRom(raw)
    header = struct.unpack_from("<8I", rom.arm9OverlayTable, 7 * 32)
    data = ndspy.codeCompression.decompress(rom.files[header[6]])
    base, end = header[1], header[1] + len(data)
    build = ROOT / "android64/build/ilp32"
    config = ROOT / "decomp/config/arm9/overlays/ov007"
    symbols, names = {}, {}
    for line in (config / "symbols.txt").read_text().splitlines():
        match = re.match(r"(\S+) kind:(\w+)(?:\(([^)]*)\))? addr:(0x[0-9a-f]+)", line)
        if not match:
            continue
        name, kind, attrs, address = match[1], match[2], match[3] or "", int(match[4], 16)
        size = re.search(r"size=(0x[0-9a-f]+)", attrs)
        entry = symbols.setdefault(address, {"address": address, "kind": kind, "names": [],
            "size": int(size[1], 16) if size else 0, "thumb": "thumb" in attrs})
        entry["names"].append(name); names[name] = entry
    ordered = sorted(symbols)
    next_address = {address: ordered[i + 1] for i, address in enumerate(ordered[:-1])}
    relocs = {}
    for line in (config / "relocs.txt").read_text().splitlines():
        match = re.match(r"from:(0x[0-9a-f]+) kind:(\w+) to:(0x[0-9a-f]+) module:(.*)", line)
        if match:
            relocs[int(match[1], 16)] = (match[2], int(match[3], 16), match[4])

    def word(address):
        if not base <= address <= end - 4:
            raise ValueError("Address escapes overlay 7")
        return struct.unpack_from("<I", data, address - base)[0]

    evidence = defaultdict(lambda: defaultdict(set))
    independent = {}

    def propose(eu, cn, proof, anchor=False):
        if symbols.get(eu, {}).get("kind") == "function" and proof.startswith("ARM-relocations:"):
            # A unique literal only proposes a function boundary. Regional
            # edits can move the literal pool; a real branch target wins.
            for old in list(evidence[eu]):
                if all(p.startswith("unique-code-reference-to:") for p in evidence[eu][old]):
                    del evidence[eu][old]
        evidence[eu][cn].add(proof)
        if anchor:
            independent[eu] = cn

    pointers = defaultdict(list)
    for offset in range(0, len(data) - 3, 4):
        pointers[word(base + offset)].append(base + offset)
    classes = []
    for name, vt in sorted(names.items()):
        if not name.startswith("_ZTV"):
            continue
        suffix = name[4:]
        ti, ts = names.get("_ZTI" + suffix), names.get("_ZTS" + suffix)
        if not ti or not ts:
            continue
        name_offsets = [at - ti["address"] for at, rel in relocs.items()
                        if ti["address"] <= at < ti["address"] + 16 and rel[1] == ts["address"]]
        if len(name_offsets) != 1:
            continue
        needle = suffix.encode("ascii") + b"\0"
        if data.count(needle) != 1:
            continue
        cn_name = base + data.index(needle)
        table_size = next_address[vt["address"]] - vt["address"]
        # The final class vtable has an unnamed tail before BSS. Use its real
        # relocation slots instead of treating that tail as additional methods.
        offsets = [at - vt["address"] for at in relocs if vt["address"] <= at < vt["address"] + table_size]
        if not offsets:
            continue
        table_size = max(offsets) + 4
        matches = []
        for ref in pointers[cn_name]:
            cn_ti = ref - name_offsets[0]
            for ti_ref in pointers[cn_ti]:
                cn_vt = ti_ref + 4
                if cn_vt + table_size > end:
                    continue
                methods = []
                valid = True
                for offset in range(0, table_size, 4):
                    rel = relocs.get(vt["address"] + offset)
                    value = word(cn_vt + offset)
                    if rel:
                        if rel[0] != "load" or not 0x02004000 <= (value & ~1) < end:
                            valid = False; break
                        if rel[2] == "overlay(7)":
                            if symbols.get(rel[1], {}).get("kind") != "function" or not base <= value < header[4]:
                                valid = False; break
                            methods.append((rel[1], value & ~1))
                    elif value:
                        valid = False; break
                if valid and methods:
                    matches.append((cn_ti, cn_vt, methods))
        if len(matches) != 1:
            continue
        cn_ti, cn_vt, methods = matches[0]
        propose(ts["address"], cn_name, "exact-rtti-name", True)
        propose(ti["address"], cn_ti, "rtti-record", True)
        propose(vt["address"], cn_vt, "rtti-vtable", True)
        for eu, cn in methods:
            propose(eu, cn, "rtti-vtable-slot:" + suffix, True)
        classes.append({"name": suffix, "ique_vtable": hex(cn_vt), "methods": len(methods)})
    # Exact source-comment and mathematical anchors, independent of function
    # offsets. These also recover small helpers absent from the initial walk.
    exact_strings, fixed_schemas = [], {}
    regional_schemas = set()
    item_report = json.loads((build / "title-items-validated.json").read_text(encoding="utf-8"))
    if item_report["rom_sha256"] != ROM_SHA256:
        raise ValueError("ItemView schema report belongs to another ROM")
    for row in item_report["records"]:
        eu, cn, size = row["eu_address"], row["ique_address"], row["bytes"]
        if row["symbol"] not in symbols[eu]["names"] or not base <= cn <= end - size:
            raise ValueError("ItemView schema names or bounds differ")
        if hashlib.sha256(data[cn - base:cn - base + size]).hexdigest() != row["sha256"]:
            raise ValueError("ItemView source bytes differ from the validated report")
        if row["literal_pool"] is not None and word(row["literal_pool"]) != cn:
            raise ValueError("ItemView source literal differs from the validated report")
        propose(eu, cn, "validated-regional-ItemView:" + row["schema"], True)
        fixed_schemas[eu] = (size, "validated-regional-ItemView:" + row["schema"])
        regional_schemas.add(eu)
    for eu, text in ((0x02102dc4, b"global data\0"), (0x02103234, b"2DEffect\0"),
                     (0x02103240, b"touch_panel\0"), (0x0210324c, b"pad\0")):
        if data.count(text) != 1:
            raise ValueError("Exact title allocation name is not unique")
        cn = base + data.index(text)
        propose(eu, cn, "exact-source-allocation-name", True)
        fixed_schemas[eu] = (len(text), "exact-source-allocation-name")
        exact_strings.append({"symbol": symbols[eu]["names"][0], "ique_address": cn,
                              "bytes": len(text), "text": text[:-1].decode()})
    patterns = {
        0x020d7aa0: struct.pack("<9I", *[(1 << (4 * i)) - 1 for i in range(9)]),
        0x020d7ac4: struct.pack("<16I", *[0x11111111 * i for i in range(16)]),
        0x020d7d94: struct.pack("<12H", 8, 16, 32, 64, 8, 8, 16, 32, 16, 32, 32, 64),
    }
    for eu, pattern in patterns.items():
        if data.count(pattern) != 1:
            raise ValueError("Mathematical title table is not unique")
        propose(eu, base + data.index(pattern), "exact-pixel-mask-or-OBJ-height-table", True)
        fixed_schemas[eu] = (len(pattern), "exact-pixel-mask-or-OBJ-height-table")
    # Regional edits shortened Work's texture loop, so the old whole-function
    # offset walk is inapplicable. Verify the actual Chinese light loads and
    # their three-word copies independently before accepting these vectors.
    regional_instructions = {
        0x020c8404: 0xe59f2240, 0x020c8408: 0xe3a0000c,
        0x020c8410: 0xe0202095, 0x020c8418: 0xe8900007,
        0x020c8420: 0xe8830007, 0x020c8490: 0xe59f21c0,
        0x020c84a0: 0xe8920007, 0x020c84b0: 0xe8850007,
        0x020cd5f8: 0xe59f0054, 0x020cd604: 0xe8900007,
        0x020cd608: 0xe8830007, 0x020c2e00: 0xe350000c,
        0x020c2f14: 0xe59f1028, 0x020c2f18: 0xe59f2020,
        0x020c2f1c: 0xe7d13000, 0x020c2f24: 0xe5823018,
    }
    for at, instruction in regional_instructions.items():
        if word(at) != instruction:
            raise ValueError("Chinese light/message instruction differs at " + hex(at))
    regional_vectors = [
        (0x020d7c28, 0x020e2d80, 0x020c8658, (61440, -65536, -20480)),
        (0x020d7c34, 0x020e2d8c, 0x020c864c, (-4096, 4096, 4096) * 3),
        (0x020d7dac, 0x020e2f04, 0x020cd654, (0, 0, 4096)),
    ]
    for eu, cn, pool, values in regional_vectors:
        if word(pool) != cn or struct.unpack_from("<" + "i" * len(values), data, cn - base) != values:
            raise ValueError("Chinese light vector literal or contents differ")
        propose(eu, cn, "Chinese-ARM-literal-and-Vector3-copy", True)
        fixed_schemas[eu] = (len(values) * 4, "Chinese-ARM-literal-and-Vector3-copy")
    spring = data[0x020e2cd8 - base:0x020e2cd8 - base + 168]
    if word(0x020c5c34) != 0x020e2cd8 or word(0x020c4eb8) != 0x020e2cd8:
        raise ValueError("Picker constructor/update disagree on spring table")
    if hashlib.sha256(spring).hexdigest() != "a7b5c91850165a41af756a89d6c80bb480798062ad3b95f051edcbbc6f6083de":
        raise ValueError("Picker's seven six-int parameter rows differ")
    propose(0x020d7b80, 0x020e2cd8, "picker-constructor-update-literals-and-seven-source-row-indices", True)
    fixed_schemas[0x020d7b80] = (168, "seven-source-indexed-six-s32-spring-rows")
    # Chinese message kinds use a single LDRB [table, kind], whereas the
    # retained native consumer uses [kind][language]. Repeating each verified
    # Chinese value across six columns preserves that Chinese behavior.
    message_lines = data[0x020e2c00 - base:0x020e2c00 - base + 13]
    if word(0x020c2f44) != 0x020e2c00 or word(0x020c2f40) != 0x0210df38:
        raise ValueError("Chinese message kind/window literals differ")
    if hashlib.sha256(message_lines).hexdigest() != "2e1cf0271224bd467e1093fd518f81f4fb29517ad2c99e73b2a7110b4caede51":
        raise ValueError("Chinese message first-line table differs")
    propose(0x020d7b04, 0x020e2c00, "Chinese-LDRB-kind-only-message-table", True)
    regional_schemas.add(0x020d7b04)
    for eu, cn in list(independent.items()):
        references = [at for at in pointers[cn] if at < header[4]]
        if len(references) != 1:
            continue
        for at, (kind, target, module) in relocs.items():
            if kind != "load" or target != eu or module != "overlay(7)":
                continue
            owner = next((value for value in symbols.values() if value["kind"] == "function"
                          and value["address"] <= at < value["address"] + value["size"]), None)
            if owner and owner["address"] not in evidence:
                start = references[0] - (at - owner["address"])
                if base <= start < header[4]:
                    propose(owner["address"], start, "unique-code-reference-to:" + hex(eu))

    # Source-sized tables in Work_Create's display builder and unit020b2764.
    # Their native consumers independently establish the element count.
    typed_sizes = {0x020d7e28: 4 * 4, 0x020d7e38: 6 * 4, 0x020d7e50: 6 * 4,
                   0x020d7e68: 6 * 4, 0x020d7ec8: 8 * 4,
                   0x020d7a24: 8 * 2, 0x020d7ee8: 3 * 3 * 4}
    typed_pointer_tables = set(typed_sizes) - {0x020d7a24}
    typed_sizes.update({eu: size for eu, (size, _) in fixed_schemas.items()})
    typed_sizes.update({0x020d7a5c: 12, 0x020d7a84: 28, 0x02102ddc: 28})
    for name in ("sPortraitStrokePointCounts", "sPortraitStrokeXCoords", "sPortraitStrokeYCoords",
                 "sPortraitStrokeProgressThresholds"):
        if name in names:
            address = names[name]["address"]
            typed_sizes[address] = 24
            typed_pointer_tables.add(address)
    portrait_source = (ROOT / "decomp/src/unnamed/ov007/func_ov007_020bbe60.c").read_text()
    for match in re.finditer(r"extern const ([^;]+?) (data_ov007_[0-9a-f]+)\[(\d+)\];", portrait_source):
        address = names[match[2]]["address"]
        typed_sizes[address] = int(match[3]) * 4
        if "*" in match[1]:
            typed_pointer_tables.add(address)
    rejected, walked, walked_data = [], set(), set()
    branch_sites = defaultdict(list)
    for at in range(base, header[4], 4):
        instruction = word(at)
        if instruction & 0x0e000000 == 0x0a000000:
            immediate = (instruction & 0xffffff) << 2
            if immediate & 0x02000000:
                immediate -= 0x04000000
            target = at + 8 + immediate
            if instruction >> 28 == 15:
                target += ((instruction >> 24) & 1) << 1
            branch_sites[target].append(at)
    for iteration in range(48):
        current = {eu: next(iter(values)) for eu, values in evidence.items() if len(values) == 1}
        changed_data = False
        for eu, cn in list(current.items()):
            if symbols.get(eu, {}).get("kind") != "data" or eu in walked_data:
                continue
            size = next_address.get(eu, eu) - eu
            if size <= 0 or cn + size > end:
                continue
            if eu in typed_sizes:
                size = typed_sizes[eu]
                # These arrays contain either module pointers or explicit zero
                # sentinels. The byte-pair layer table has no pointers.
                if eu in typed_pointer_tables and any(word(cn + i) and not base <= word(cn + i) < end
                    for i in range(0, size, 4)):
                    continue
                if eu + size in symbols and eu != 0x020d7a5c and eu not in regional_schemas and eu + size not in regional_schemas:
                    propose(eu + size, cn + size, "typed-table-end:" + hex(eu))
            elif next_address.get(eu) not in current or current[next_address[eu]] - cn != size:
                continue
            proposals, failure = [], False
            for at, (kind, target, module) in relocs.items():
                if not eu <= at < eu + size or module != "overlay(7)":
                    continue
                value = word(cn + at - eu)
                if kind != "load" or not base <= (value & ~1) < end + header[3]:
                    failure = True; break
                if symbols.get(target, {}).get("kind") == "function":
                    value &= ~1
                if target in independent and independent[target] != value:
                    failure = True; break
                proposals.append((target, value))
            if failure:
                continue
            walked_data.add(eu)
            for target, value in proposals:
                propose(target, value, "bounded-data-pointer:" + hex(eu))
                changed_data = True
        current = {eu: next(iter(values)) for eu, values in evidence.items() if len(values) == 1}
        pending = [(eu, cn) for eu, cn in current.items()
                   if symbols.get(eu, {}).get("kind") == "function" and eu not in walked]
        if not pending and not changed_data:
            # Callback-only functions are absent from the forward call tree.
            # Recover a boundary only when at least two known call-site offsets
            # agree and yield exactly one candidate, then run the full ordinary
            # relocation validator on that body in the next iteration.
            added = False
            for eu, entry in symbols.items():
                if entry["kind"] != "function" or eu in evidence or entry["thumb"]:
                    continue
                calls = [(at - eu, current[target]) for at, (kind, target, module) in relocs.items()
                         if eu <= at < eu + entry["size"] and module == "overlay(7)"
                         and kind in ("arm_call", "arm_call_thumb") and target in current]
                if len(calls) < 2:
                    continue
                possible = {at - calls[0][0] for at in branch_sites[calls[0][1]]}
                for offset, target in calls[1:]:
                    possible &= {at - offset for at in branch_sites[target]}
                possible = {cn for cn in possible if base <= cn < header[4] - entry["size"]}
                if len(possible) == 1:
                    propose(eu, possible.pop(), "unique-multiple-call-site-pattern")
                    added = True
            if added:
                continue
            break
        for eu, cn in pending:
            walked.add(eu)
            entry = symbols[eu]
            if entry["thumb"] or cn + entry["size"] > header[4]:
                continue
            proposals, failure = [], None
            for at, (kind, target, module) in relocs.items():
                if not eu <= at < eu + entry["size"]:
                    continue
                native_at = cn + at - eu
                instruction = word(native_at)
                if kind in ("arm_call", "arm_call_thumb"):
                    if instruction & 0x0e000000 != 0x0a000000:
                        failure = "ARM branch opcode mismatch"; break
                    immediate = (instruction & 0xffffff) << 2
                    if immediate & 0x02000000:
                        immediate -= 0x04000000
                    value = native_at + 8 + immediate
                    if instruction >> 28 == 15:
                        value += ((instruction >> 24) & 1) << 1
                elif kind == "load":
                    value = instruction
                else:
                    failure = "unsupported relocation: " + kind; break
                if module != "overlay(7)":
                    if not 0x02000000 <= target < 0x02400000 and value != target:
                        failure = "absolute platform constant differs"; break
                    continue
                if symbols.get(target, {}).get("kind") == "function":
                    value &= ~1
                if not base <= value < end + header[3]:
                    failure = "overlay target outside image/BSS"; break
                if target in independent and independent[target] != value:
                    failure = "independent anchor conflicts"; break
                proposals.append((target, value))
            if failure:
                rejected.append({"function": entry["names"][0], "ique_address": hex(cn), "reason": failure})
                continue
            for target, value in proposals:
                propose(target, value, "ARM-relocations:" + entry["names"][0])

    inventory = json.loads((build / "full-native-compile.json").read_text(encoding="utf-8"))
    # The entry build recompiles regional adaptations without rewriting the
    # full inventory. Prefer its current source records when available.
    replacement_path = build / "entry-compile.json"
    if replacement_path.exists():
        replacements = {row["source"].replace("\\", "/"): row for row in
            json.loads(replacement_path.read_text(encoding="utf-8"))["results"]}
        inventory["results"] = [replacements.get(row["source"].replace("\\", "/"), row)
                                for row in inventory["results"]]
    modules, _ = load_layout(ROOT)
    units = [row for row in inventory["results"] if "ov007" in modules.get(row["source"].replace("\\", "/"), [])]
    definitions = {name for row in inventory["results"] if row["compiled"] for name in row["defined_symbols"]}
    referenced = {name for row in units if row["compiled"] for name in row["undefined_symbols"]}
    unresolved = sorted(name for name in referenced if name not in definitions)
    initialized = [name for name in unresolved if names.get(name, {}).get("kind") == "data"]
    bss = [name for name in unresolved if names.get(name, {}).get("kind") == "bss"]
    current = {eu: next(iter(values)) for eu, values in evidence.items() if len(values) == 1}
    # Follow the source-declared portrait tables with their actual point counts.
    # These are byte coordinates and s32 thresholds, not address-sized records.
    for points, xs, ys, progress, strokes in (
        (0x020cf700, 0x020d7ffc, 0x020d8074, 0x020d80ec, 30),
        (0x020cfa70, 0x020d8464, 0x020d84ec, 0x020d8574, 34),
        (0x020cfb84, 0x020d85fc, 0x020d8690, 0x020d8724, 36),
        (0x020cef80, 0x020d7f0c, 0x020d7f5c, 0x020d7fac, 20),
        (0x020cf96c, 0x020d82e4, 0x020d8364, 0x020d83e4, 32),
        (0x020cf8ec, 0x020d8164, 0x020d81e4, 0x020d8264, 32)):
        counts = struct.unpack_from("<" + "I" * strokes, data, current[points] - base)
        if not all(0 < n <= 256 for n in counts): raise ValueError("Invalid portrait stroke count")
        for table, stride in ((xs, 1), (ys, 1), (progress, 4)):
            for i, count in enumerate(counts):
                rel = relocs.get(table + i * 4)
                cn = word(current[table] + i * 4)
                if not cn: continue
                if not rel or rel[0] != "load" or rel[2] != "overlay(7)" or current.get(rel[1]) != cn:
                    raise ValueError("Portrait coordinate target differs")
                size = count * stride
                if not base <= cn <= end - size: raise ValueError("Portrait points escape overlay")
                typed_sizes[rel[1]] = max(typed_sizes.get(rel[1], 0), size)
    # Embedded BTA files have absolute pointers already. Derive key-array extents
    # from all material BTAKeyRange records (the same five ranges the sampler
    # reads), so shared scalar/short arrays need no guessed adjacent boundary.
    for file_index in range(9):
        rel = relocs.get(0x020d7ee8 + file_index * 4)
        if not rel: continue
        file_eu = rel[1]; file_cn = current[file_eu]
        frames, pad, scales, rotations, translations, count, pad2, materials = struct.unpack_from("<HHIIIHHI", data, file_cn - base)
        if not 0 < frames <= 4096 or pad or pad2 or not 0 < count <= 256:
            raise ValueError("Invalid embedded BTA header")
        extents = [0, 0, 0]
        for i in range(count):
            at = materials + i * 28
            if not base <= at <= end - 28: raise ValueError("BTA materials escape overlay")
            for channel in range(5):
                keys, first = struct.unpack_from("<HH", data, at - base + 8 + channel * 4)
                if not 0 < keys <= frames: raise ValueError("BTA key count exceeds its frame count")
                group = 0 if channel < 2 else 1 if channel == 2 else 2
                extents[group] = max(extents[group], first + keys)
        for offset, cn, extent, stride in zip((4, 8, 12), (scales, rotations, translations), extents, (4, 2, 4)):
            target = relocs.get(file_eu + offset)
            if not target or current.get(target[1]) != cn or target[2] != "overlay(7)":
                raise ValueError("BTA key array target differs")
            if not base <= cn <= end - extent * stride: raise ValueError("BTA key array escapes overlay")
            typed_sizes[target[1]] = max(typed_sizes.get(target[1], 0), extent * stride)
    if 0x02102ddc in current and 0x02102ef8 in current:
        widths = current[0x02102ddc] + 28
        if widths + 256 != current[0x02102ef8] or any(value > 16 for value in data[widths - base:widths - base + 256]):
            raise ValueError("Title glyph advance table does not match the 256-glyph interface")
        propose(0x02102df8, widths, "window-struct-and-font-bank-boundaries", True)
        fixed_schemas[0x02102df8] = (256, "bounded-glyph-widths")
    if 0x020d7a34 in current and 0x020d7a44 in current:
        headings = current[0x020d7a34]
        expected = bytes((10, 11, 12, 0, *range(10), 0, 0))
        if headings + len(expected) != current[0x020d7a44] or data[headings - base:headings - base + 16] != expected:
            raise ValueError("Title slot/digit glyph sequence differs")
        propose(0x020d7a38, headings + 4, "complete-slot-and-digit-glyph-sequence", True)
        fixed_schemas[0x020d7a34] = (4, "slot-glyph-sequence")
        fixed_schemas[0x020d7a38] = (12, "decimal-glyph-sequence")
    current = {eu: next(iter(values)) for eu, values in evidence.items() if len(values) == 1}
    main_names = {}
    for line in (ROOT / "decomp/config/arm9/symbols.txt").read_text().splitlines():
        match = re.match(r"(\S+) kind:.* addr:(0x[0-9a-f]+)", line)
        if match:
            main_names.setdefault(int(match[2], 16), []).append(match[1])
    main_verified = {int(row["eu_address"], 16): int(row["ique_address"], 16)
        for row in json.loads((build / "imported-data.json").read_text(encoding="utf-8"))["accepted"]}

    def native_name(eu, module="overlay(7)"):
        choices = symbols[eu]["names"] if module == "overlay(7)" and eu in symbols else main_names.get(eu, [])
        native = [native_game_name(name) for name in choices if native_game_name(name) in definitions]
        return native[0] if native else (choices[0] if choices else None)

    def binary_file_size(cn):
        if not base <= cn <= end - 16:
            return None
        magic, bom, version, total, head, blocks = struct.unpack_from("<4sHHIHH", data, cn - base)
        if magic not in (b"NCCG", b"NCCL", b"NCOB", b"NCSC"):
            return None
        if bom != 0xfeff or head != 16 or not 1 <= blocks <= 16 or not 16 <= total <= end - cn:
            raise ValueError("Invalid embedded title file header")
        cursor, records = cn + 16, []
        for _ in range(blocks):
            if cursor + 8 > cn + total:
                raise ValueError("Embedded title block escapes file")
            kind = data[cursor - base:cursor - base + 4]
            count = word(cursor + 4)
            if count < 8 or cursor + count > cn + total or any(c < 32 or c > 126 for c in kind):
                raise ValueError("Invalid embedded title block")
            records.append((kind, cursor + 8, count - 8)); cursor += count
        if cursor != cn + total:
            raise ValueError("Embedded title block sizes do not cover the file")
        kind, block, size = records[0]
        if magic == b"NCCG":
            width, height, mode = word(block), word(block + 4), word(block + 8)
            if kind != b"CHAR" or not 1 <= width <= 255 or not 1 <= height <= 255 or mode > 1 or size != 12 + width * height * (64 if mode else 32):
                raise ValueError("Character tile dimensions disagree with payload")
        elif magic == b"NCCL":
            colors = word(block) * word(block + 4)
            if kind != b"PALT" or colors > 0xffff or size != 8 + colors * 2:
                raise ValueError("Palette dimensions disagree with payload")
        elif magic == b"NCOB":
            if kind != b"CELL" or len(records) < 4 or records[3][0] != b"ANIM":
                raise ValueError("Sprite bank misses its cell/animation blocks")
            cell_count = word(block); at = block + 4
            if cell_count > 1024:
                raise ValueError("Invalid sprite cell count")
            for _ in range(cell_count):
                if at + 4 > block + size:
                    raise ValueError("Truncated sprite cell")
                count = word(at); at += 4 + count * 20
                if at > block + size:
                    raise ValueError("Sprite OAM records escape their block")
            if at != block + size:
                raise ValueError("Sprite cell bytes are unaccounted for")
            _, anim, anim_size = records[3]
            anim_count = word(anim); at = anim + 4
            if anim_count > 1024:
                raise ValueError("Invalid sprite animation count")
            for _ in range(anim_count):
                if at + 12 > anim + anim_size:
                    raise ValueError("Truncated sprite animation")
                frames = word(at + 8); at += 12
                for _ in range(frames):
                    if at + 24 > anim + anim_size or struct.unpack_from("<H", data, at - base)[0] >= cell_count:
                        raise ValueError("Sprite animation frame escapes its cell table")
                    at += 24
            if at != anim + anim_size:
                raise ValueError("Sprite animation bytes are unaccounted for")
        return total

    imported, rejected_data = {}, []
    for eu, cn in sorted(current.items()):
        entry = symbols.get(eu, {})
        if entry.get("kind") != "data" or any(native_game_name(name) in definitions for name in entry["names"]):
            continue
        if any(name.startswith(("_ZTI", "_ZTV")) for name in entry["names"]):
            continue
        following = next_address.get(eu)
        size = following - eu if following else 0
        rule = None
        file_size = binary_file_size(cn)
        if file_size:
            size, rule = file_size, "validated-nitro-binary-blocks-and-consumer-layout"
        elif eu in fixed_schemas:
            size, rule = fixed_schemas[eu]
        elif eu in typed_sizes:
            size, rule = typed_sizes[eu], "source-sized-title-builder-table"
        elif eu == 0x02103290:
            size, rule = 24, "six-source-declared-menu-hooks"
        elif eu == 0x02102dc4:
            size, rule = len(b"global data\0"), "exact-source-heap-name"
        elif following in current and current[following] - cn == size:
            rule = "matching-adjacent-symbol-boundaries"
        if not rule or not 0 < size <= end - cn:
            rejected_data.append({"symbols": entry["names"], "reason": "no independently bounded schema"}); continue
        fixes, failure = [], None
        for at, (kind, target, module) in relocs.items():
            if not eu <= at < eu + size:
                continue
            # Nitro files contain pixel/tile/index/offset data, not host
            # pointers. The decomp's heuristic relocation list also labels a
            # few coincidental colour words as addresses (e.g. 020eddc8).
            # The validated consumer schema requires preserving those bytes.
            if file_size:
                continue
            expected = current.get(target) if module == "overlay(7)" else main_verified.get(target)
            name = native_name(target, module)
            if kind != "load" or not name or expected is None or (word(cn + at - eu) & ~1) != (expected & ~1):
                failure = "unverified pointer target at " + hex(at); break
            fixes.append({"offset": at - eu, "target": name, "target_eu": target, "module": module})
        if failure:
            rejected_data.append({"symbols": entry["names"], "reason": failure}); continue
        imported[eu] = {"symbols": entry["names"], "eu_address": eu, "ique_address": cn,
                        "bytes": size, "rule": rule, "relocations": fixes,
                        "sha256": hashlib.sha256(data[cn - base:cn - base + size]).hexdigest()}
    # Unresolved transitive references remain real link failures. Do not delete
    # records to hide their missing targets or substitute zeros for the pointers.
    imported_names = {name for row in imported.values() for name in row["symbols"]}
    message_row = {"symbols": symbols[0x020d7b04]["names"], "eu_address": 0x020d7b04,
                   "ique_address": 0x020e2c00, "bytes": 13, "native_bytes": 78,
                   "rule": "Chinese-kind-only-values-repeated-for-native-six-language-stride",
                   "relocations": [], "sha256": hashlib.sha256(message_lines).hexdigest(),
                   "transformation": "repeat-each-byte-six-times"}
    imported[0x020d7b04] = message_row
    imported_names.update(message_row["symbols"])
    remaining = [name for name in initialized if name not in imported_names]
    # Preserve aliasing whenever validated records overlap (embedded files have
    # interior labels). Unknown gaps are never emitted as reassuring zero data.
    ranges = []
    for row in sorted(imported.values(), key=lambda x: x["ique_address"]):
        if row.get("transformation"):
            continue
        lo, hi = row["ique_address"], row["ique_address"] + row["bytes"]
        if ranges and lo <= ranges[-1][1]:
            ranges[-1][1] = max(ranges[-1][1], hi)
        else:
            ranges.append([lo, hi])
    assembly = []
    native_labels, pointer_fixes = defaultdict(list), {}
    for row in imported.values():
        if row.get("transformation"):
            continue
        native_labels[row["ique_address"]] += row["symbols"]
        for fix in row["relocations"]:
            at = row["ique_address"] + fix["offset"]
            if at in pointer_fixes and pointer_fixes[at] != fix["target"]:
                raise ValueError("Conflicting overlapping title pointer relocation")
            pointer_fixes[at] = fix["target"]
    for lo, hi in ranges:
        assembly += [f'.section .data.ov007.verified_{lo:x},"aw",%progbits', '.balign 4']
        at = lo
        while at < hi:
            for name in native_labels.get(at, []):
                assembly += [f'.global {name}', f'.hidden {name}', name + ':']
            if at in pointer_fixes:
                assembly.append('.word ' + pointer_fixes[at]); at += 4
            else:
                stop = min(hi, at + 16)
                stop = min([stop] + [p for p in native_labels if at < p < stop]
                           + [p for p in pointer_fixes if at < p < stop])
                assembly.append('.byte ' + ','.join(str(x) for x in data[at - base:stop - base])); at = stop
    assembly += ['.section .data.ov007.cn_message_lines,"aw",%progbits', '.balign 4']
    for name in message_row["symbols"]:
        assembly += [f'.global {name}', f'.hidden {name}', name + ':']
    assembly.append('.byte ' + ','.join(str(value) for value in message_lines for _ in range(6)))
    assembly += ['.section .note.GNU-stack,"",%progbits']
    (build / "title-data.partial.S").write_text("\n".join(assembly) + "\n", encoding="utf-8")
    # BSS has an independent zero-initialization contract. Preserve all original
    # intra-array offsets in one native block; source-owned globals keep their
    # own definitions and must also be reset by a future activation provider.
    bss_asm = ['.section .bss.sm64ds_ov007,"aw",%nobits', '.balign 32',
               '.global sm64ds_ov007_bss', '.hidden sm64ds_ov007_bss', 'sm64ds_ov007_bss:']
    owned_bss = []
    at = 0x02103340
    for eu, entry in sorted(symbols.items()):
        if entry["kind"] != "bss":
            continue
        if eu > at:
            bss_asm.append('.space ' + str(eu - at))
        at = eu
        owned = [name for name in entry["names"] if native_game_name(name) in definitions]
        if owned:
            owned_bss.append({"eu_address": hex(eu), "symbols": owned})
        else:
            for name in entry["names"]:
                bss_asm += [f'.global {name}', f'.hidden {name}', name + ':']
    bss_asm += ['.space ' + str(0x02104c40 - at), '.global sm64ds_ov007_bss_end',
                '.hidden sm64ds_ov007_bss_end', 'sm64ds_ov007_bss_end:', '.section .note.GNU-stack,"",%progbits']
    (build / "title-bss.S").write_text("\n".join(bss_asm) + "\n", encoding="utf-8")
    candidates = []
    for eu, values in sorted(evidence.items()):
        candidates.append({"eu_address": hex(eu), "symbols": symbols.get(eu, {}).get("names", []),
                           "kind": symbols.get(eu, {}).get("kind"), "independent_anchor": eu in independent,
                           "candidates": [{"ique_address": hex(cn), "evidence": sorted(proof)} for cn, proof in values.items()],
                           "conflicting": len(values) != 1})
    report = {"rom_sha256": ROM_SHA256, "title_module_ready": False, "runtime_candidate_import_allowed": False,
              "source_units": len(units), "compiled_units": sum(row["compiled"] for row in units),
              "failed_units": [row["source"] for row in units if not row["compiled"]],
              "initialized_globals_missing": initialized, "bss_globals_missing": bss,
              "other_undefined_symbols": [name for name in unresolved if name not in initialized and name not in bss],
              "classes": classes, "address_candidates": candidates, "rejected_function_walks": rejected,
              "verified_ascii_records": exact_strings,
              "verified_imports": list(imported.values()), "rejected_data_imports": rejected_data,
              "verified_import_bytes": sum(hi - lo for lo, hi in ranges),
              "remaining_initialized_globals": remaining,
              "native_bss_bytes": 0x1900, "source_owned_bss_requiring_reset": owned_bss,
              "next_validation": ["Follow Work_Create builder table edges into typed texture/palette/item records",
                  "Validate compressed assets by decoder and exact decoded sizes before bounded import",
                  "Relocate every code/data pointer to a native symbol after independent target validation",
                  "Reset original 0x1900 BSS and source-owned state on module activation"]}
    (build / "title-data-audit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({"source_units": len(units), "compiled_units": report["compiled_units"],
                      "missing_initialized_globals": len(initialized), "missing_bss_globals": len(bss),
                      "rtti_classes": len(classes), "address_candidates": len(candidates),
                      "conflicting_candidates": sum(c["conflicting"] for c in candidates),
                      "verified_imports": len(imported), "verified_import_bytes": report["verified_import_bytes"],
                      "remaining_initialized_globals": len(remaining), "title_module_ready": False}))


if __name__ == "__main__":
    main()
