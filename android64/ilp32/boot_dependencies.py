"""Resolve the original ROM's boot/title relocation graph to current source TUs.

This is a source integration inventory, not a claim that every dependency can
run unchanged on Android. IRQ, card, audio, and ARM assembly require native HAL.
"""
import bisect
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "port/tools"))
from boot_reach import Graph


def main():
    output = ROOT / "android64/build/ilp32"
    output.mkdir(parents=True, exist_ok=True)
    graph = Graph(str(ROOT / "decomp"))
    seeds = ["_ZN9dScBoot_c13InitResourcesEv", "_ZN9dScBoot_c8BehaviorEv",
             "_Z19dScBoot_c_classInitv"]
    # Include the next title scene's initialization and loop when named in ROM.
    seeds += [name for name in graph.name2 if "dScDSMT_c" in name and
              ("InitResources" in name or "Behavior" in name or "Render" in name)]
    ranges = {}
    for module in graph.mods:
        path = ROOT / "decomp/config/arm9"
        if module != "main":
            path /= "overlays/" + module
        path /= "delinks.txt"
        entries, source = [], None
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("src/") and line.endswith(":"):
                source = line[:-1]
            match = re.search(r'\.(?:text|init)\s+start:0x([\da-f]+) end:0x([\da-f]+)', line)
            if source and match:
                entries.append((int(match[1], 16), int(match[2], 16), source))
        entries.sort()
        ranges[module] = ([entry[0] for entry in entries], entries)
    symbols, sources, missing = [], set(), []
    for name in sorted(graph.closure(seeds)):
        module, address, size = graph.name2[name]
        starts, entries = ranges[module]
        index = bisect.bisect_right(starts, address) - 1
        if index < 0 or address >= entries[index][1]:
            missing.append({"name": name, "module": module, "address": hex(address)})
            continue
        source = entries[index][2]
        if (ROOT / "decomp" / source).suffix in {".c", ".cpp"}:
            sources.add("decomp/" + source)
        symbols.append({"name": name, "module": module, "address": hex(address), "source": source})
    report = {"seeds": seeds, "mapped_symbol_count": len(symbols), "source_count": len(sources),
              "mapped_symbols": symbols, "unmapped_symbols": missing,
              "note": "Conservative relocation closure, including data and callback references"}
    (output / "boot-dependencies.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    (output / "boot-sources.txt").write_text("\n".join(sorted(sources)) + "\n", encoding="utf-8")
    print(json.dumps({"seeds": seeds, "mapped_symbols": len(symbols), "sources": len(sources),
                      "unmapped_symbols": len(missing)}))


if __name__ == "__main__":
    main()
