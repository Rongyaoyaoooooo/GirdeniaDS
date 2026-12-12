"""Compile game sources with 32-bit object layouts into native AArch64 code.

Clang's arm64_32 frontend supplies the ILP32 C++ layout. LLVM emits AArch64
assembly with GNU ILP32 data layout. The assembly is packaged in an ELF64 object
for the Android native host, with 32-bit game relocations retained explicitly.
This requires a low-address native host and reviewed platform call boundaries.
"""

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import re
import concurrent.futures
import threading
from compatibility import write_overlay
from guest_symbols import native_game_name
from mmio_ir import instrument
from source_layout import load_layout
from data_aliases import load_aliases, attach_aliases


ROOT = Path(__file__).resolve().parents[2]
BUILD = ROOT / "android64/build/ilp32"
import os
NDK = Path(os.environ["ANDROID_NDK_HOME"])
sys.path.insert(0, str(ROOT / "android64/build/python"))
BACKEND_LOCK = threading.Lock()
COMPAT_OVERLAY = None
ISOLATE_RUNTIME = True
CONFIGURATION_SHA256 = ""
NATIVE_MMIO = False
MODULE_INITIALIZERS = False
SOURCE_MODULES = {}
CTOR_ORDER = {}
DATA_ALIASES = load_aliases(ROOT)


def run(command, log):
    result = subprocess.run([str(part) for part in command], cwd=ROOT,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            encoding="utf-8", errors="replace")
    log.write_text(result.stdout, encoding="utf-8")
    if result.returncode:
        raise RuntimeError(result.stdout)


def initialize_backend():
    import llvmlite.binding as llvm
    llvm.initialize_all_targets()
    llvm.initialize_all_asmprinters()
    target = llvm.Target.from_triple("aarch64-unknown-linux-gnu_ilp32")
    # Android reserves x18 for platform use. Game-generated code must preserve it.
    machine = target.create_target_machine(features="+reserve-x18", reloc="static")
    return llvm, machine


def split_sections(ir):
    # Frontend -ffunction-sections is a driver option, not retained in bitcode.
    # Preserve individual GC units explicitly when using an independent backend.
    lines = []
    for line in ir.splitlines():
        if line.startswith("define ") and ' section "' not in line:
            symbol = re.search(r'@([a-zA-Z0-9_.$]+)\(', line)
            if symbol:
                line = line[:-1] + 'section ".text.' + symbol[1] + '" {'
        elif line.startswith("@") and ' section "' not in line and ' alias ' not in line:
            symbol = re.match(r'@([a-zA-Z0-9_.$]+) = ', line)
            if symbol and not symbol[1].startswith("llvm.") and not re.search(r'= (?:external|extern_weak) ', line):
                index = line.find(", align ")
                if index < 0:
                    index = len(line)
                prefix = ".rodata." if re.search(r"\bconstant\b", line[:index]) else ".data."
                line = line[:index] + ', section "' + prefix + symbol[1] + '"' + line[index:]
        lines.append(line)
    return "\n".join(lines) + "\n"


def lower_legacy_branch_comparisons(ir):
    # LLVM 18 permits a constant-expression comparison as a branch condition;
    # LLVM 20 requires an ordinary instruction. Retain the comparison itself.
    result, counter = [], 0
    for line in ir.splitlines():
        match = re.match(r'(\s*)br i1 icmp (\w+) \((ptr .+), ptr (null|@[a-zA-Z0-9_.$]+)\)(, .*)', line)
        if match:
            name = f"%sm64ds_legacy_cmp_{counter}"
            counter += 1
            result.append(f"{match[1]}{name} = icmp {match[2]} {match[3]}, {match[4]}")
            line = f"{match[1]}br i1 {name}{match[5]}"
        result.append(line)
    return "\n".join(result) + "\n"


def compile_source(source, stem, llvm, machine):
    toolchain = NDK / "toolchains/llvm/prebuilt/windows-x86_64"
    clang = toolchain / "bin/clang++.exe"
    ir = BUILD / f"{stem}.ll"
    assembly = BUILD / f"{stem}.s"
    object_file = BUILD / f"{stem}.o"
    is_c = source.suffix == ".c" and not source.read_text(encoding="utf-8").startswith("//cpp")
    flags = ["--target=arm64_32-apple-watchos", "-x", "c" if is_c else "c++",
             "-std=c11" if is_c else "-std=c++17", "-O2", "-ffreestanding",
             "-fno-exceptions", "-fno-rtti", "-fno-pic", "-fno-pie",
             "-fno-stack-protector", "-fpack-struct=4", "-fno-strict-aliasing", "-fwrapv",
             "-ffunction-sections", "-fdata-sections", "-Wno-unknown-pragmas", "-nostdlibinc",
             "-isystem", toolchain / "sysroot/usr/include",
             "-isystem", toolchain / "sysroot/usr/include/aarch64-linux-android",
             "-I", ROOT / "decomp/include"]
    if COMPAT_OVERLAY is not None:
        flags += ["-ivfsoverlay", COMPAT_OVERLAY]
    run([clang, *flags, "-S", "-emit-llvm", source, "-o", ir], BUILD / f"{stem}-frontend.log")
    # LLVM 20 changed the spelling of the optional GEP range annotation.
    # Removing this optimizer promise preserves the pointer calculation.
    ir_text = re.sub(r"\binrange\s+(?=i\d+\s)", "", ir.read_text(encoding="utf-8"))
    ir_text = lower_legacy_branch_comparisons(ir_text)
    mmio_accesses = 0
    if NATIVE_MMIO:
        ir_text, mmio_accesses = instrument(ir_text)
    # Discard Apple CPU tuning and reserve Android's platform register on every
    # function; per-function target attributes otherwise override the machine.
    ir_text = re.sub(r'"target-cpu"="[^"]*"', '"target-cpu"="generic"', ir_text)
    ir_text = re.sub(r'"target-features"="[^"]*"',
                     '"target-features"="+neon,+fp-armv8,+reserve-x18"', ir_text)
    ir_text = ir_text.replace('section "__TEXT,__StaticInit,regular,pure_instructions"', '')
    ir_text = split_sections(ir_text)
    with BACKEND_LOCK:
        module = llvm.parse_assembly(ir_text)
        module.triple = "aarch64-unknown-linux-gnu_ilp32"
        module.data_layout = str(machine.target_data)
        # The game lives in one statically linked, low-address native image.
        # Hidden references bind directly instead of using a host-sized GOT.
        for value in [*module.global_variables, *module.functions]:
            if ISOLATE_RUNTIME:
                value.name = native_game_name(value.name)
            if value.linkage.name not in {"internal", "private"}:
                value.visibility = "hidden"
        module.verify()
        text = machine.emit_assembly(module)
        definitions = [v.name for v in [*module.functions, *module.global_variables]
                       if not v.is_declaration and v.linkage.name not in {"internal", "private"}]
        undefined = [v.name for v in [*module.functions, *module.global_variables]
                     if v.is_declaration and not v.name.startswith("llvm.")]
        module.close()
    # Android's CRT walks 8-byte initializer entries. Game entries are 4-byte
    # pointers and must be invoked explicitly after entering the low stack.
    text = re.sub(r'\.section\s+\.init_array(?:\.([0-9]+))?,"aw",@init_array',
                  lambda m: '.section sm64ds_init32' + ('.' + m[1] if m[1] else '')
                  + ',"a",@progbits', text)
    text = re.sub(r'\.section\s+\.fini_array(?:\.([0-9]+))?,"aw",@fini_array',
                  lambda m: '.section sm64ds_fini32' + ('.' + m[1] if m[1] else '')
                  + ',"a",@progbits', text)
    # The standalone GNU backend defaults to legacy constructor sections.
    # Its reverse priority convention is normalized here before link sorting.
    for legacy, destination in (("ctors", "init"), ("dtors", "fini")):
        text = re.sub(r'\.section\s+\.' + legacy + r'(?:\.([0-9]+))?,"aw",@progbits',
                      lambda m: '.section sm64ds_' + destination + '32'
                      + ('.' + str(65535 - int(m[1])) if m[1] else '') + ',"a",@progbits', text)
    source_key = source.relative_to(ROOT).as_posix()
    module_names = SOURCE_MODULES.get(source_key, ["platform"])
    if MODULE_INITIALIZERS:
        if len(module_names) != 1 and "sm64ds_init32" in text:
            raise RuntimeError("Constructor source belongs to multiple ROM modules: " + source_key)
        module_name = module_names[0]
        order = CTOR_ORDER.get(source_key, 0xffffffff)
        text = text.replace(".section sm64ds_init32", f".section sm64ds_init32.{module_name}.{order:08x}")
        text = text.replace(".section sm64ds_fini32", f".section sm64ds_fini32.{module_name}.{order:08x}")
    text, attached = attach_aliases(text, definitions, DATA_ALIASES)
    definitions += attached
    assembly.write_text(text, encoding="utf-8")
    run([clang, "--target=aarch64-linux-android30", "-c", assembly, "-o", object_file],
        BUILD / f"{stem}-assembler.log")
    return {
        "source": str(source.relative_to(ROOT)),
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "object": str(object_file.relative_to(ROOT)),
        "object_sha256": hashlib.sha256(object_file.read_bytes()).hexdigest(),
        "game_pointer_bytes": 4,
        "host_instruction_set": "AArch64",
        "game_data_layout": str(machine.target_data),
        "configuration_sha256": CONFIGURATION_SHA256,
        "runtime_isolated": ISOLATE_RUNTIME,
        "native_mmio_accesses": mmio_accesses,
        "rom_modules": module_names,
        "defined_symbols": definitions,
        "undefined_symbols": undefined,
    }


def main():
    global COMPAT_OVERLAY, ISOLATE_RUNTIME, CONFIGURATION_SHA256, NATIVE_MMIO
    global MODULE_INITIALIZERS, SOURCE_MODULES, CTOR_ORDER
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sources", nargs="*", type=Path)
    parser.add_argument("--source-list", type=Path)
    parser.add_argument("--jobs", type=int, default=4)
    parser.add_argument("--runtime", choices=("game", "native"), default="game",
                        help="native is only for probes with explicitly reviewed LP64 calls")
    parser.add_argument("--mmio", choices=("direct", "native"), default="direct")
    parser.add_argument("--initializers", choices=("flat", "modules"), default="flat")
    parser.add_argument("--report", type=Path, default=BUILD / "compile-report.json")
    args = parser.parse_args()
    BUILD.mkdir(parents=True, exist_ok=True)
    COMPAT_OVERLAY = write_overlay(ROOT, BUILD)
    ISOLATE_RUNTIME = args.runtime == "game"
    NATIVE_MMIO = args.mmio == "native"
    MODULE_INITIALIZERS = args.initializers == "modules"
    SOURCE_MODULES, CTOR_ORDER = load_layout(ROOT)
    configuration = hashlib.sha256()
    for file in [Path(__file__), Path(__file__).with_name("guest_symbols.py"),
                 Path(__file__).with_name("compatibility.py"), COMPAT_OVERLAY.parent / "manifest.json",
                 Path(__file__).with_name("mmio_ir.py"),
                 Path(__file__).with_name("source_layout.py"),
                 Path(__file__).with_name("data_aliases.py"),
                 *sorted((ROOT / "decomp/include").rglob("*.h"))]:
        configuration.update(file.read_bytes())
    configuration.update(args.runtime.encode("ascii"))
    configuration.update(args.mmio.encode("ascii"))
    configuration.update(args.initializers.encode("ascii"))
    CONFIGURATION_SHA256 = configuration.hexdigest()
    llvm, machine = initialize_backend()
    sources = list(args.sources)
    if args.source_list:
        sources.extend(Path(line) for line in args.source_list.read_text(encoding="utf-8").splitlines()
                       if line.strip() and not line.startswith("#"))
    if not sources:
        parser.error("provide sources or --source-list")
    def compile_one(source):
        source = source.resolve()
        # Probe builds and game builds use different runtime bindings. Never
        # overwrite an engine object with a differently configured probe object.
        key = str(source).encode() + source.read_bytes() + CONFIGURATION_SHA256.encode("ascii")
        stem = source.stem + "-" + hashlib.sha256(key).hexdigest()[:12]
        try:
            row = compile_source(source, stem, llvm, machine)
            row["compiled"] = True
        except RuntimeError as error:
            row = {"source": str(source.relative_to(ROOT)), "compiled": False, "error": str(error)}
        print("COMPILED" if row["compiled"] else "BLOCKED", row["source"], flush=True)
        return row
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as pool:
        results = list(pool.map(compile_one, dict.fromkeys(sources)))
    args.report.write_text(json.dumps({"llvm_version": llvm.llvm_version_info,
                                      "configuration_sha256": CONFIGURATION_SHA256,
                                      "runtime": args.runtime, "results": results}, indent=2),
                           encoding="utf-8")
    return 0 if all(row["compiled"] for row in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
