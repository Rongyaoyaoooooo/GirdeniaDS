"""Package the fully validated title data with native relocation/reset images."""
import csv
import hashlib
import json
import re
from compile import BUILD, ROOT, NDK, run


def main():
    audit = json.loads((BUILD / "title-data-audit.json").read_text(encoding="utf-8"))
    if audit["remaining_initialized_globals"] or audit["failed_units"] or audit["source_owned_bss_requiring_reset"]:
        raise ValueError("Title data audit remains incomplete")
    source = (BUILD / "title-data.partial.S").read_text(encoding="utf-8")
    # Translate regional program handles into the preserved source handle space.
    handles = next(row for row in audit["verified_imports"] if "data_ov007_020d7584" in row["symbols"])
    handle_at = handles["ique_address"] + 36 * 2
    eu = {row["path"]: int(row["handle"]) for row in csv.DictReader((BUILD / "engine-handles.tsv").open(encoding="utf-8"), delimiter="\t")}
    cn = {int(row["handle"]): row["path"] for row in csv.DictReader((ROOT / "android64/build/ique-assets/build/assets/handles.tsv").open(encoding="utf-8"), delimiter="\t")}
    if cn[0x807] != "data/wipe/wipe_star.bmd" or eu[cn[0x807]] != 0x806:
        raise ValueError("Regional wipe handle schema differs")
    sections, current, position, translated = [], None, None, False
    for line in source.splitlines():
        if line.startswith(".section .data.ov007."):
            current = {"lines": [line], "payload": []}; sections.append(current)
            match = re.search("verified_([0-9a-f]+)", line)
            position = int(match[1], 16) if match else None
        elif line.startswith(".section"):
            current = None
        elif current is not None:
            if line.startswith(".byte "):
                values = [int(value) for value in line[6:].split(",")]
                if position is not None:
                    for i in range(len(values)):
                        if position + i == handle_at:
                            assert values[i:i+2] == [7, 8]
                            values[i:i+2] = [6, 8]; translated = True
                    position += len(values)
                line = ".byte " + ",".join(map(str, values))
                current["payload"].append(line)
            elif line.startswith(".word "):
                current["payload"].append(line)
                if position is not None: position += 4
            current["lines"].append(line)
    if not translated: raise ValueError("Verified wipe handle was not packaged")
    output, records = [], []
    for i, section in enumerate(sections):
        target, template = f"sm64ds_title_data_{i}", f"sm64ds_title_initial_{i}"
        output += [section["lines"][0], ".balign 4", f"{target}:", *section["lines"][1:]]
        output += [f'.section .rodata.sm64ds_title_template_{i},"a",%progbits', ".balign 4", f"{template}:", *section["payload"], f"{template}_end:"]
        records.append((target, template))
    output += ['.section .rodata.sm64ds_title_reset,"a",%progbits', ".balign 4",
               ".global sm64ds_title_reset_records", ".hidden sm64ds_title_reset_records", "sm64ds_title_reset_records:"]
    output += [f".word {target}, {template}, {template}_end - {template}" for target, template in records]
    output += [".global sm64ds_title_reset_records_end", ".hidden sm64ds_title_reset_records_end", "sm64ds_title_reset_records_end:", '.section .note.GNU-stack,"",%progbits']
    # -fno-rtti omits compiler descriptors, while the original menu metadata
    # still refers to this ROM-proven single-inheritance descriptor.
    ti = next(r for r in audit["address_candidates"] if "_ZTI9dScDSMT_c" in r["symbols"])
    if not ti["independent_anchor"] or ti["conflicting"]: raise ValueError("Title RTTI anchor differs")
    output += ['.section .data.sm64ds_title_typeinfo,"aw",%progbits', '.balign 4',
               '.global _ZTI9dScDSMT_c', '.hidden _ZTI9dScDSMT_c', '_ZTI9dScDSMT_c:',
               '.word _ZTVN3abi20__si_class_type_infoE + 8, _ZTS9dScDSMT_c, _ZTI8dScene_c']
    assembly = BUILD / "title-data.S"
    assembly.write_text("\n".join(output) + "\n", encoding="utf-8")
    clang = NDK / "toolchains/llvm/prebuilt/windows-x86_64/bin/clang++.exe"
    for name in ("title-data", "title-bss"):
        run([clang, "--target=aarch64-linux-android30", "-c", BUILD / (name + ".S"), "-o", BUILD / (name + ".o")], BUILD / (name + "-compile.log"))
    manifest = {"rom_sha256": audit["rom_sha256"], "validated_records": len(audit["verified_imports"]),
        "reset_regions": len(records), "native_bss_bytes": audit["native_bss_bytes"],
        "regional_handle_translation": {"slot": 36, "ique": 0x807, "native_source": 0x806, "path": cn[0x807]},
        "assembly_sha256": hashlib.sha256(assembly.read_bytes()).hexdigest(), "title_module_ready": True}
    (BUILD / "title-runtime.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__": main()
