"""Validate remaining main-module constants used by the real title scene."""
import hashlib
import json
from pathlib import Path
import struct
import sys
from compile import BUILD, ROOT, NDK, run
from prepare_boot_data import ROM_SHA256


def main():
    raw = Path(sys.argv[1]).read_bytes()
    if hashlib.sha256(raw).hexdigest() != ROM_SHA256: raise ValueError("Wrong ROM")
    sys.path.insert(0, str(ROOT.parent / "ndspy"))
    import ndspy.rom
    import ndspy.codeCompression
    rom = ndspy.rom.NintendoDSRom(raw); data = ndspy.codeCompression.decompress(rom.arm9)
    base = rom.arm9RamAddress
    mapping = {r["symbol"]: r for r in json.loads((BUILD / "ique-arm9-map-exploratory.json").read_text())["symbols"]}
    def candidate(name):
        r = mapping[name]
        if r["conflicting"] or len(r["candidates"]) != 1: raise ValueError("Unconfirmed candidate")
        return int(r["candidates"][0]["ique_address"], 16)
    def read(at, size):
        if not base <= at <= base + len(data) - size: raise ValueError("Record exceeds ARM9")
        return data[at-base:at-base+size]
    def word(at): return struct.unpack("<I", read(at, 4))[0]
    rows, assembly = [], []
    def emit(name, at, payload, rule):
        if read(at, len(payload)) != payload: raise ValueError("Schema differs: " + name)
        rows.append(dict(symbol=name, ique_address=hex(at), bytes=len(payload), rule=rule,
                         sha256=hashlib.sha256(payload).hexdigest()))
        assembly.extend([f'.section .data.title_main_{name},"aw",%progbits', '.balign 4',
                         f'.global {name}', f'.hidden {name}', name + ':', '.byte ' + ','.join(map(str,payload))])
    half = candidate("data_02099f94")
    model = bytes([1,2,4,0,1,2,4,0]) + struct.pack("<3i8H",4096,4096,4096,4,8,16,32,64,128,256,512)
    if read(half - 20, len(model)) != model or data.count(model) != 1: raise ValueError("Model interpolation/scale/texture dimensions differ")
    for name, offset, size in (("data_02099f80",-20,4),("data_02099f84",-16,4),
                               ("data_02099f88",-12,12),("data_02099f94",0,16)):
        emit(name, half+offset, read(half+offset,size), "unique-mathematical-interpolation-scale-and-eight-texture-half-sizes")
    sublevel = candidate("SUBLEVEL_LEVEL_TABLE")
    levels = read(sublevel, 52)
    if hashlib.sha256(levels).hexdigest() != "3a7f6b77acbc1ba9f4109ad82cfe13549a1f9a183bc058c1d4a5bf30143b389c":
        raise ValueError("Unexpected course map")
    emit("SUBLEVEL_LEVEL_TABLE", sublevel, levels, "source-52-sublevel-lookup-and-all-valid-course-identifiers")
    stage = candidate("gNextSublevel"); last = candidate("gLastCourseSublevel")
    if last != stage + 20 or read(stage, 28) != bytes([255,0,0,0])*5 + struct.pack("<I",6) + bytes([0,1,2,3]):
        raise ValueError("Independent stage sentinels and adjacent character array differ")
    for name, offset in (("gNextSublevel",0),("data_02092114",4),("gLastCourseSublevel",20),("data_02092128",24)):
        emit(name,stage+offset,read(stage+offset,4),"two-independent-stage-boundaries-and-fixed-boot-sentinels")
    seed = word(0x0206e6f4)
    if word(0x0206e6f8) != 0x41c64e6d or word(0x0206e6fc) != 0x3039 or word(seed) != 1:
        raise ValueError("Original MSL LCG seed/literal schema differs")
    emit("random_next",seed,struct.pack("<I",1),"MSL-rand-code-literal-LCG-constants-and-initial-seed")
    ranges = word(0x02020fa8)
    if word(0x02020fac) != ranges+2 or word(0x02020f44) != 0xe3a0e061:
        raise ValueError("Chinese message range literal/98-entry loop differs")
    pairs = [struct.unpack("<HH",read(ranges+i*4,4)) for i in range(98)]
    if pairs[0] != (0,0) or pairs[-1] != (8000,630) or any(a[0]>=b[0] or a[1]>=b[1] for a,b in zip(pairs,pairs[1:])):
        raise ValueError("Message IDs/index ranges differ")
    emit("data_0208eeec",ranges,read(ranges,392),"original-98-entry-ID-range-loop-and-monotonic-711-message-indexes")
    # Preserve the second halfword's identity within the same native allocation.
    assembly += ['.global data_0208eeee','.hidden data_0208eeee','.set data_0208eeee, data_0208eeec + 2']
    for name, index, end in (("OV075_BSS_END",75,True),("OV100_TEXT_START",100,False)):
        meta = struct.unpack_from("<8I",rom.arm9OverlayTable,index*32)
        value = meta[1]+meta[2]+meta[3] if end else meta[1]
        assembly += [f'.global {name}',f'.hidden {name}',f'.set {name}, {hex(value)}']
    assembly += ['.section .note.GNU-stack,"",%progbits']
    source = BUILD / "title-main-data.S"; source.write_text("\n".join(assembly)+"\n",encoding="utf-8")
    clang = NDK / "toolchains/llvm/prebuilt/windows-x86_64/bin/clang++.exe"
    run([clang,"--target=aarch64-linux-android30","-c",source,"-o",BUILD/"title-main-data.o"],BUILD/"title-main-data-compile.log")
    (BUILD/"title-main-data.json").write_text(json.dumps(dict(rom_sha256=ROM_SHA256,records=rows),indent=2),encoding="utf-8")
    print(json.dumps(dict(records=len(rows),bytes=sum(r["bytes"] for r in rows))))


if __name__ == "__main__": main()
