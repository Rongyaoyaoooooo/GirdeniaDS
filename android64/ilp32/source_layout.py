"""Read source-module ownership and constructor order from the pinned decomp."""
from collections import defaultdict
import json
import re


def load_layout(root):
    modules = defaultdict(set)
    configuration = root / "decomp/config/arm9"
    paths = [("main", configuration / "delinks.txt")]
    paths += [(path.parent.name, path) for path in (configuration / "overlays").glob("ov*/delinks.txt")]
    for module, path in paths:
        for line in path.read_text(encoding="utf-8").splitlines():
            if line.startswith("src/") and line.endswith(":"):
                modules["decomp/" + line[:-1]].add(module)
    ctor_order = {}
    for path in (root / "decomp/config/tu_manifest.d").rglob("*.json"):
        manifest = json.loads(path.read_text(encoding="utf-8"))
        source = manifest.get("promoted_source") or manifest.get("source")
        if not source:
            continue
        for section in manifest.get("sections", []):
            if section.get("name") == ".ctor":
                key = "decomp/" + source
                address = int(section["start"], 16)
                ctor_order[key] = min(ctor_order.get(key, address), address)
    return {key: sorted(value) for key, value in modules.items()}, ctor_order


def inventory(root, report):
    modules, order = load_layout(root)
    constructors = []
    for row in report["results"]:
        if not row["compiled"]:
            continue
        source = row["source"].replace("\\", "/")
        assembly = (root / row["object"]).with_suffix(".s")
        text = assembly.read_text(encoding="utf-8")
        if re.search(r"\.section\s+sm64ds_init32", text):
            constructors.append({"source": source, "modules": modules.get(source, []),
                                 "rom_ctor_order": hex(order[source]) if source in order else None})
    return constructors
