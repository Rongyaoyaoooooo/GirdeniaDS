"""Build isolated ov002 data and measure the real stage link, without enabling gameplay."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
import sys

from compile import BUILD, NDK, ROOT
from prepare_boot_data import ROM_SHA256
from source_layout import load_layout


def make_data(rom, rows):
    config = ROOT / "decomp/config/arm9/overlays/ov002"
    ov = rom.loadArm9Overlays({2})[2]
    raw = ov.data
    start = ov.staticInitStart - ov.ramAddress
    ctors = struct.unpack_from("<27I", raw, start)
    if (len(raw) != ov.ramSize or ov.bssSize != 0x3800 or ov.staticInitEnd - ov.staticInitStart != 108
            or ctors[-1] or not all(ov.ramAddress <= x < ov.staticInitStart and x % 4 == 0 for x in ctors[:-1])):
        raise ValueError("Unexpected ASMC ov002 layout")
    # The start of the initializer code and end of initialized data move by
    # DIFFERENT amounts between regions. Validate both against the tables.
    ro_delta = ctors[0] - 0x02100560
    bss_delta = ov.ramAddress + ov.ramSize - 0x0210d9a0
    words = set(struct.unpack_from(f"<{start // 4}I", raw))
    symbols = {}
    for line in (config / "symbols.txt").read_text().splitlines():
        match = re.match(r"(\S+) kind:(data|bss)\S* addr:(0x[\da-f]+)", line)
        if match:
            symbols[int(match[3], 16)] = (match[1], match[2])
    definitions = {s for r in rows if r["compiled"] for s in r["defined_symbols"]}
    player = next(r for r in rows if Path(r["source"]).name == "d_a_ply_methods.cpp")
    handles = set(player["defined_symbols"])
    relocs = {}
    for line in (config / "relocs.txt").read_text().splitlines():
        match = re.match(r"from:(0x[\da-f]+) kind:(\w+) to:(0x[\da-f]+) module:(\S+)", line)
        if match:
            relocs[int(match[1], 16)] = (match[2], int(match[3], 16), match[4])
    emitted = []
    assembly = ['.section .rodata.sm64ds_stage_player,"a",@progbits', '.p2align 2']

    def label(eu, kind, delta):
        name, actual = symbols[eu]
        if kind != actual or name in definitions or not re.fullmatch(r"\w+", name):
            raise ValueError(f"Unexpected symbol owner {name}")
        emitted.append(dict(name=name, eu=hex(eu), asmc=hex(eu + delta), kind=kind))
        assembly.extend([f".global {name}", f".hidden {name}", f".type {name},%object", name + ":"])

    first, tables, end = 0x020ff0ec, 0x020ff2f0, 0x02100000
    if any(first <= address < tables for address in relocs):
        raise ValueError("Unexpected pointer in player scalar span")
    for address in range(first, end, 4):
        pos = address + ro_delta - ov.ramAddress
        if address in symbols:
            if address + ro_delta not in words:
                raise ValueError(f"No ASMC reference to {address:x}")
            label(address, "data", ro_delta)
        observed, = struct.unpack_from("<I", raw, pos)
        if address < tables:
            assembly.append(f".word 0x{observed:08x}")
            continue
        kind, target, module = relocs[address]
        name, storage = symbols[target]
        if (kind != "load" or module != "overlay(2)" or storage != "bss"
                or not 0x0210e14c <= target < 0x02110924 or name not in handles
                or observed != target + bss_delta):
            raise ValueError(f"Unconfirmed player resource at {address:x}")
        assembly.append(f".word {name}")
    # Recover the *address* of the category dispatch table from the original
    # LoadObjects literal. The .data shift here differs from both .rodata and
    # BSS. Require the entire 15-entry function sequence before relocating.
    literal, table = 0x020fe3c4, 0x0210cbb8
    if relocs[literal] != ("load", table, "overlay(2)"):
        raise ValueError("Unexpected level object dispatch literal")
    asmc_table, = struct.unpack_from("<I", raw, literal + ro_delta - ov.ramAddress)
    loaders = next(r for r in rows if Path(r["source"]).name == "LevelObjects.cpp")
    methods = {int(addr, 16): name for name, addr in re.findall(
        r"(\S+) kind:function\(arm,\S+\) addr:(0x[\da-f]+)", (config / "symbols.txt").read_text())
        if name in loaders["defined_symbols"]}
    label(table, "data", asmc_table - table)
    expected = []
    for i in range(15):
        kind, target, module = relocs[table + 4*i]
        if kind != "load" or module != "overlay(2)" or target not in methods:
            raise ValueError(f"Unknown object loader {i}")
        expected.append(target + ro_delta)
        assembly.append(".word " + methods[target])
    pattern = struct.pack("<15I", *expected)
    if raw.count(pattern) != 1 or raw.find(pattern) != asmc_table - ov.ramAddress:
        raise ValueError("Category table does not match ASMC")

    def emit_bytes(eu, asmc, size):
        pos = asmc - ov.ramAddress
        if not (ov.staticInitEnd <= asmc and 0 < size <= len(raw) - pos):
            raise ValueError(f"Invalid data span at {asmc:x}")
        label(eu, "data", asmc - eu)
        for k in range(pos, pos+size, 16):
            assembly.append(".byte " + ",".join(map(str, raw[k:min(k+16, pos+size)])))
        emitted[-1]["bytes"] = size

    for address, size in [(0x0210cb5c, 20), (0x0210cb70, 24), (0x0210cb88, 48), (0x0210cbf4, 652)]:
        dest = address + asmc_table - table
        references = [struct.unpack_from("<I", raw, k + ro_delta - ov.ramAddress)[0]
                      for k, r in relocs.items() if k < 0x020ff014 and r == ("load", address, "overlay(2)")]
        if set(references) != {dest} or any(address <= k < address+size for k in relocs):
            raise ValueError(f"Inconsistent level object data at {address:x}")
        pos = dest - ov.ramAddress
        if address == 0x0210cb88 and set(struct.unpack_from("<24H", raw, pos)) != {0x15c, 0x161, 0x162}:
            raise ValueError("Unexpected door actor IDs")
        if address == 0x0210cbf4 and max(struct.unpack_from("<326H", raw, pos)) >= 0x187:
            raise ValueError("Actor ID exceeds registry")
        emit_bytes(address, dest, size)

    # The ASMC pause, score and HUD labels have regional sprite counts and
    # ordering. Recover each pointer from its ARM9 literal, using independently
    # mapped neighbors on both sides. OAM::Render stops on attr3 == 0xffff.
    import ndspy.codeCompression
    arm9 = ndspy.codeCompression.decompress(rom.arm9)
    mapping = json.loads((BUILD / "ique-arm9-map-exploratory.json").read_text(encoding="utf-8"))
    anchors = {int(r["eu_address"], 16): int(r["candidates"][0]["ique_address"], 16)
               for r in mapping["symbols"] if not r["conflicting"]}
    oam = {}
    for src, target in re.findall(r"from:(0x[\da-f]+) kind:load to:(0x[\da-f]+) module:overlay\(2\)",
                                  (config.parent.parent / "relocs.txt").read_text()):
        src, target = int(src, 16), int(target, 16)
        if not (target in (0x0210c548, 0x0210c6e0, 0x0210c6f0, 0x0210c700, 0x0210c718, 0x0210c720,
                           0x0210c728, 0x0210caf4, 0x0210cb14, 0x0210cb4c)
                or 0x0210ce90 <= target <= 0x0210d420 and symbols[target][0].startswith("data_ov002_")
                or target == 0x0210d250):
            continue
        left = max(k for k in anchors if k < src)
        right = min(k for k in anchors if k > src)
        shift = anchors[left] - left
        if anchors[right] - right != shift:
            raise ValueError("Uncertain ARM9 literal range")
        dest, = struct.unpack_from("<I", arm9, src+shift-rom.arm9RamAddress)
        if oam.setdefault(target, dest) != dest:
            raise ValueError("Conflicting OAM references")
    if len(oam) != 33:
        raise ValueError("Unexpected HUD symbol count")
    prev_end = 0
    for target, dest in sorted(oam.items(), key=lambda x: x[1]):
        if dest < prev_end or dest < ov.staticInitEnd or dest % 4:
            raise ValueError("Invalid sprite table location")
        for size in range(8, 129, 8):
            a0, a1, a2, link = struct.unpack_from("<4H", raw, dest-ov.ramAddress+size-8)
            if a0 >> 14 == 3 or link not in (0, 0xffff):
                raise ValueError(f"Invalid sprite descriptor at {dest:x}")
            if link == 0xffff:
                break
        else:
            raise ValueError("Missing sprite terminator")
        emit_bytes(target, dest, size)
        prev_end = dest + size
    # Only the three unowned holes in the ov002 BSS. Never shadow C++ objects.
    owned = [(int(x, 16), int(y, 16)) for x, y in re.findall(
        r"\.bss start:(0x[\da-f]+) end:(0x[\da-f]+)", (config / "delinks.txt").read_text())]
    assembly += ['.section .bss.sm64ds_stage_hud,"aw",@nobits', '.p2align 2',
                 '.global sm64ds_stage_extra_bss', 'sm64ds_stage_extra_bss:']
    for low, high in [(0x02110aec, 0x02110afc), (0x02111144, 0x02111160), (0x02111178, 0x02111190)]:
        if any(a < high and low < b for a, b in owned):
            raise ValueError("BSS overlaps source storage")
        for address in range(low, high, 4):
            if address in symbols:
                label(address, "bss", bss_delta)
            assembly.append(".zero 4")
    assembly += ['.global sm64ds_stage_extra_bss_end', 'sm64ds_stage_extra_bss_end:',
                 '.section .note.GNU-stack,"",%progbits']
    (BUILD / "stage-data.S").write_text("\n".join(assembly) + "\n", encoding="utf-8")
    return dict(rom_sha256=ROM_SHA256, ctor_count=len(ctors)-1, symbols=emitted,
                scalar_bytes=tables-first, relocated_handles=(end-tables)//4, object_loaders=len(expected),
                rodata_delta=hex(ro_delta), bss_delta=hex(bss_delta), hud_tables=len(oam))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path)
    args = parser.parse_args()
    blob = args.rom.read_bytes()
    if hashlib.sha256(blob).hexdigest() != ROM_SHA256:
        raise ValueError("Unexpected ROM")
    sys.path.insert(0, str(ROOT.parent / "ndspy"))
    import ndspy.rom
    rows = json.loads((BUILD / "engine-source-inventory.json").read_text())["results"]
    modules, _ = load_layout(ROOT)
    units = {k for k, v in modules.items() if "ov002" in v}
    compiled = {Path(r["source"]).as_posix() for r in rows if r["compiled"]}
    report = make_data(ndspy.rom.NintendoDSRom(blob), rows)
    report.update(source_units=len(units), uncompiled=sorted(units - compiled))
    tools = NDK / "toolchains/llvm/prebuilt/windows-x86_64/bin"
    base = "android64/build/ilp32/"
    subprocess.run([tools / "clang++.exe", "--target=aarch64-linux-android30", "-c",
                    base+"stage-data.S", "-o", base+"stage-data.o"], cwd=ROOT, check=True)
    rsp = (BUILD / "engine-link.rsp").read_text(encoding="utf-16")
    if rsp.count('"'+base+'sm64ds-native-engine"') != 1:
        raise ValueError("Unexpected engine output path")
    rsp = rsp.replace("engine.map", "stage-link.map").replace(base+"sm64ds-native-engine", base+"stage-link-trial")
    roots = ["_Z20dScStage_c_classInitv", "g_profile_PLAYER", "__sinit_ov002_021019d0"]
    rsp += '\n"' + base + 'stage-data.o"\n' + '\n'.join('"--undefined='+k+'"' for k in roots)
    (BUILD / "stage-link.rsp").write_text(rsp, encoding="utf-16")
    result = subprocess.run([tools / "ld.lld.exe", "@"+base+"stage-link.rsp"], cwd=ROOT,
                            capture_output=True, encoding="utf-8", errors="replace")
    log = result.stderr + result.stdout
    (BUILD / "stage-link.log").write_text(log, encoding="utf-8")
    missing = sorted(set(re.findall(r"undefined (?:hidden )?symbol: (\S+)", log)))
    report.update(linked=result.returncode == 0, roots=roots, missing=missing, missing_count=len(missing),
                  gameplay_ready=False)
    (BUILD / "stage-audit.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps({k:v for k,v in report.items() if k not in ("missing", "symbols")}))
    if result.returncode:
        print(log[:450], file=sys.stderr)
    return result.returncode


if __name__ == "__main__":
    raise SystemExit(main())
