"""Emit cartridge address-point aliases in the native owner's ELF section.

Linker-script PROVIDE aliases can retain their target even when their original
reference is discarded. Assembler aliases attached to the owner's section obey
ordinary section GC and also preserve the one-storage rule for BSS globals.
"""
from collections import defaultdict
import re


def load_aliases(root):
    groups = defaultdict(list)
    for line in (root / "decomp/config/arm9/symbols.txt").read_text().splitlines():
        match = re.match(r"(\S+) kind:(data|bss)(?:\([^)]*\))? addr:(0x[\da-f]+)", line)
        if match:
            groups[match[3]].append(match[1])
    result = []
    for names in groups.values():
        tables = [name for name in names if name.startswith("_ZTV")]
        if len(tables) == 1:
            result += [(name, tables[0], 8) for name in names if name.startswith("data_")]
    result.append(("data_020a0ea0", "_ZN6Memory14defaultHeapPtrE", 0))
    return result


def attach_aliases(assembly, definitions, aliases):
    lines, added = [], []
    for alias, owner, offset in aliases:
        if owner in definitions and alias not in definitions:
            lines += [f".global {alias}", f".hidden {alias}", f".set {alias}, {owner} + {offset}"]
            added.append(alias)
    return assembly + "\n" + "\n".join(lines) + "\n", added
