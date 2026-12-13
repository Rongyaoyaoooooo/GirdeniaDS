"""Assemble ASMC data for a separate native courtyard executable."""
import json
import csv
import re
import struct
from compile import ROOT, BUILD

MODULES = [2, 9, 62, 69, 85, 89, 94, 100, 98, 102, 10, 63, 80, 3, 14, 78, 84, 91, 95, 15, 79, 37, 58]


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def generate(rom, rows, roots=()):
    import ndspy.codeCompression
    arm = ROOT / "decomp/config/arm9"
    data = ndspy.codeCompression.decompress(rom.arm9)
    ovs = rom.loadArm9Overlays(set(MODULES + [8, 16, 21, 36, 40, 43, 45, 47, 55]))
    sources = {s for r in rows if r["compiled"] for s in r["defined_symbols"]}
    def config(i):
        return arm / "overlays" / f"ov{i:03}" if i else arm
    sy, refs, starts = {}, {}, {}
    for i in [0, *ovs]:
        path = config(i)
        sy[i] = {int(a, 16): n for n, a in re.findall(r"(\S+) kind:\S+ addr:(0x[\da-f]+)", (path/"symbols.txt").read_text())}
        refs[i] = {int(q, 16): (int(t, 16), r) for q, t, r in re.findall(
            r"from:(0x[\da-f]+) kind:load to:(0x[\da-f]+) module:(\S+)", (path/"relocs.txt").read_text())}
        starts[i] = {n:int(a,16) for n,a in re.findall(r"^\s+\.(\w+)\s+start:(0x[\da-f]+).*kind:", (path/"delinks.txt").read_text(),re.M)}
    def read(i, a, size):
        blob, base = (ovs[i].data, ovs[i].ramAddress) if i else (data, rom.arm9RamAddress)
        check(0 <= a-base <= len(blob)-size, f"span {i} {a:x} {size}")
        return blob[a-base:a-base+size]
    def word(i,a):
        return int.from_bytes(read(i,a,4),'little')
    def emit(label, body, kind="data"):
        check(label not in labels, label)
        labels.add(label)
        asm.extend([f'.section .{kind}.court_{label},"aw",@'+('nobits' if kind=='bss' else 'progbits'),
                    '.p2align 2', '.global '+label, '.hidden '+label, label+':', *body])
    def bytes_as_asm(raw):
        return [".byte "+",".join(map(str,raw[j:j+24])) for j in range(0,len(raw),24)]
    def raw(i,a,addr,size):
        check(not any(a<=k<a+size for k in refs[i]), f"pointer in {a:x}")
        emit(sy[i][a],bytes_as_asm(read(i,addr,size)))
    def ptr(i,addr,sym,value):
        check(word(i,addr)==value, f"{i} {addr:x} {sym} {word(i,addr):x} != {value:x}")
        return ".word "+sym
    asm, labels = [], set()
    def catalog(file):
        with file.open(encoding='utf-8') as stream:
            return {int(r['handle']):r['path'] for r in csv.DictReader(stream,delimiter='\t')}
    regional=catalog(BUILD.parent/'ique-assets/build/assets/handles.tsv')
    by_path={v:k for k,v in catalog(BUILD/'engine-handles.tsv').items()}
    def handle(number):
        return by_path[regional[number]] if 0<number<0x8000 else number
    def translate(payload):
        return b''.join(struct.pack('<H',handle(v)) for v, in struct.iter_unpack('<H',payload))
    emit('data_02075620',bytes_as_asm(translate(read(0,0x2073870,24))))
    for a in (0x20755e0,0x20755f0):
        emit(f'court_{a:08x}',bytes_as_asm(translate(read(0,a-0x1db0,16))))
    # Numeric tables, fixed-size records, and cartridge-local palettes. Only
    # use these spans with the exact revision hash verified by the caller.
    for a,size,delta in [(0x20755b8,4,-0x1db0),(0x20755bc,4,-0x1db0),
                         (0x2075638,24,-0x1db0),(0x2086f14,12,-0x22e0),(0x208c178,512,-0x22e0),
                         (0x208e378,4,-0x22e0),(0x208f668,8,0xb5cc),(0x209212c,4,0xb5c8),
                         (0x2092134,4,0xb5c8),(0x2092138,4,0xb5c8),(0x2099fa4,4,0xb4cc)]:
        raw(0,a,a+delta,size)
    for addr in range(0x2075650,0x20756b0,32):
        raw(0,addr,addr-0x1db0,32)
    for addr in range(0x2092780,0x20927a0,8):
        raw(0,addr,addr+0xb5c8,8)
    for addr,count,delta,td in [(0x209214c,3,0xb5c8,-0x1db0),(0x20927a0,4,0xb5c8,0xb5c8),
                                 (0x20756f0,12,-0x1db0,0xb040),(0x2092830,3,0xb5b0,0x12bc)]:
        entries=[]
        for j in range(addr,addr+count*4,4):
            t,r=refs[0][j]
            name=sy[2 if r=="overlay(2)" else 0][t]
            entries.append(ptr(0,j+delta,name,t+td+(12 if j==0x2092838 else 0)))
        emit(sy[0][addr],entries)
    emit('data_02086ca0',[ptr(0,0x20849c0,sy[0][0x20071e0],0x20071e0),'.word 0'])
    # Message3 uses a writable number buffer and three related pixel masks.
    emit('data_02092818',['.zero 12'],'bss')
    for a,cn in [(0x209283c,0x209de54),(0x209285c,0x209de34),(0x209287c,0x209de14)]:
        raw(0,a,cn,32)
    for a,cn in [(0x209325c,0x209ecfc),(0x20937bc,0x209dec8),(0x2093d7c,0x209f25c)]:
        size=word(0,cn+8)
        check(read(0,cn,8)==b'GSEM1gmb' and 32<=size<=2048,'BMG')
        emit(sy[0][a],bytes_as_asm(read(0,cn,(size+3)&~3)))
    spa=0x2073e08
    check(read(0,spa,8)==b' APS10_1' and word(0,spa+24)==32+word(0,spa+16),'SPA')
    emit('data_02075f14',bytes_as_asm(read(0,spa,word(0,spa+24)+word(0,spa+20))))
    # Player, cutscene animation records and HUD sprites.
    raw(2,0x21000a8,0x210b188,16)
    for a in range(0x210b958,0x210b97c,12):
        raw(2,a,a+0xb100,12)
    for a in range(0x21001b0,0x21002a0,80):
        raw(2,a,a+0xb0e0,80)
    emit('data_ov002_0210b97c',[ptr(2,q+0xb100,sy[2][t],t+0xb0e0)
          for q,(t,r) in refs[2].items() if 0x210b97c<=q<0x210b988])
    # The 14 animation records end before the next object's RTTI pointer.
    raw(2,0x210bc88,0x2116d10,56)
    # SOUND_OBJ indexes seven contiguous rows. Symbols at +4, +8 and
    # +10 name fields within row zero, not the end of the table.
    sounds=read(2,0x2117108,7*12)
    check([row[0] for row in struct.iter_unpack('<iiHBB',sounds)] ==
          [32,41,33,30,34,42,33], 'sound object rows')
    raw(2,0x210c080,0x2117108,len(sounds))
    for a in [0x210c390,0x210c398,0x210c3a0,0x210c3a8,0x210c9f4,0x210c9fc,0x210ca04]:
        check(read(2,a+0xb088+6,2)==b'\xff\xff',f"sprite {a:x}")
        raw(2,a,a+0xb088,8)
    emit('data_ov002_0210ca0c',[ptr(2,q+0xb088,sy[2][t],t+0xb088)
          for q,(t,r) in refs[2].items() if 0x210ca0c<=q<0x210ca18])
    for i,a in [(55,0x2111b64),(55,0x2111b68),(55,0x2111b6c),(100,0x2148708)]:
        check(a>=starts[i]['bss'],'BSS')
        emit(sy[i][a],['.zero 4'],'bss')
    for i,a,size in [(79,0x21275ec,40),(89,0x2132880,20),(89,0x2132894,32),(89,0x21328b4,32)]:
        body=[]
        for q in range(a,a+size,4):
            if q not in refs[i]:
                body+=bytes_as_asm(read(i,q+0xb040,4))
            else:
                t,mod=refs[i][q]
                owner=int(re.search(r'\d+',mod)[0])
                body.append(ptr(i,q+0xb040,sy[owner][t],t+0xb040))
        emit(sy[i][a],body)
    # Relocate the courtyard header, object tables, paths and per-area data.
    # Exclude overlay text, init functions, profiles and vtables.
    base=0x2112228
    body=[]
    for q in range(base,0x21138fc,4):
        if q==0x2112458:
            body.append('.zero '+str(0x2112b60-q))
        if 0x2112458<=q<0x2112b60:
            continue
        if q in refs[9]:
            t,mod=refs[9][q]
            check(mod=='overlay(9)' and (base<=t<0x2112458 or 0x2112b60<=t<0x21138fc),'level pointer')
            body.append(ptr(9,q+0xb040,f'sm64ds_court_data+{t-base}',t+0xb040))
        else:
            payload=read(9,q+0xb040,4)
            if q in (0x2112be4,0x2112be8):
                payload=translate(payload)
            if q==0x2112b64:
                payload=translate(payload[:2])+payload[2:]
            value=int.from_bytes(payload,'little')
            body.append(f'.word 0x{value:08x}')
    emit('sm64ds_court_data',body)
    header=ptr(0,0x209d7d4,f'sm64ds_court_data+{0x2112bdc-base}',0x211dc1c)
    # Castle first floor. The eight area descriptors and object lists are
    # self-contained before the trap actor's tables in the data section.
    castle=0x21121c0
    end=0x2112a78
    body=[]
    for q in range(castle,end,4):
        if q in refs[10]:
            t,mod=refs[10][q]
            check(mod=='overlay(10)' and castle<=t<end,'castle pointer')
            body.append(ptr(10,q+0xb040,f'sm64ds_castle_data+{t-castle}',t+0xb040))
        else:
            payload=read(10,q+0xb040,4)
            if q in (0x21122a4,0x21122a8,0x211223c,0x2112240,0x2112244):
                payload=translate(payload)
            body+=bytes_as_asm(payload)
    emit('sm64ds_castle_data',body)
    first=ptr(0,0x209d7d8,f'sm64ds_castle_data+{0x211229c-castle}',0x211d2dc)
    # Bob-omb Battlefield. Stop before the actor-specific data. Relocate
    # all subtable pointers, including the per-mission object lists.
    field=0x2113380
    field_end=0x2114558
    body=[]
    for q in range(field,field_end,4):
        if q in refs[14]:
            t,mod=refs[14][q]
            check(mod=='overlay(14)' and field<=t<field_end,'battlefield pointer')
            body.append(ptr(14,q+0xb040,f'sm64ds_field_data+{t-field}',t+0xb040))
        else:
            payload=read(14,q+0xb040,4)
            if q in (field,0x211343c,0x2113440):
                payload=translate(payload)
            body.append(f".word 0x{int.from_bytes(payload,'little'):08x}")
    emit('sm64ds_field_data',body)
    battlefield=ptr(0,0x209d7e8,f'sm64ds_field_data+{0x2113434-field}',0x211e474)
    stages={1:header,2:first,6:battlefield}
    # (overlay, first data word, level header, end before RTTI, animation constants).
    for i,base_at,head,stop,ro in (
        (15,0x2113440,0x2113518,0x2114318,0x2112e0c),
        (37,0x21111c0,0x21111ec,0x2111780,None),
        (58,0x2111700,0x2111768,0x2111a30,None)):
        label=f'sm64ds_level_{i-8}'
        body=[]
        if ro:
            # The water animation references the material name back in .data.
            animation=[]
            for at in range(ro,ro+0x190,4):
                if at in refs[i]:
                    t,mod=refs[i][at]
                    check(mod==f'overlay({i})' and base_at<=t<stop,'animation material')
                    animation.append(ptr(i,at+0xb040,f'{label}+{t-base_at}',t+0xb040))
                else:
                    animation+=bytes_as_asm(read(i,at+0xb040,4))
            emit(label+'_anim',animation)
        for q in range(base_at,stop,4):
            if q in refs[i]:
                t,mod=refs[i][q]
                check(mod==f'overlay({i})',f'foreign level pointer {q:x}')
                if ro and ro<=t<ro+0x190:
                    sym=f'{label}_anim+{t-ro}'
                else:
                    check(base_at<=t<stop,f'level pointer {q:x}')
                    sym=f'{label}+{t-base_at}'
                body.append(ptr(i,q+0xb040,sym,t+0xb040))
            else:
                payload=read(i,q+0xb040,4)
                if q in (base_at,head+8,head+12):payload=translate(payload)
                body+=bytes_as_asm(payload)
        emit(label,body)
        stages[i-8]=ptr(0,0x209d7d0+4*(i-8),f'{label}+{head-base_at}',head+0xb040)
    emit('data_02092208',[stages.get(k,'.word 0') for k in range(52)])
    raw(8,0x2111b6c,0x211cbac,4)
    for offset in (0,12,24):
        raw(3,0x20b132c+offset,0x20bc40c+offset,12)
    check(word(0,0x209be30+12)==0x209d704 and word(0,0x209d708)==0x60003,'profile STAGE')
    emit('g_profile_STAGE',[ptr(0,0x209d704,sy[0][0x202e088],0x202f3b8),'.short 3,6'])
    check(word(0,0x209be30+4*332)==0x2084a98 and word(0,0x2084a9c)==332,'camera')
    emit('g_profile_CAMERA',[ptr(0,0x2084a98,'dCamera_c_classInit',0x200e444),'.short 332,0'])
    registration=['.word 2,3,g_profile_STAGE','.word 2,332,g_profile_CAMERA']
    check(word(0,0x209be30+16)==0x20bc794 and word(3,0x20bc798)==0x70004,'star select')
    registration.append('.word 3,4,g_profile_STAR_SELECT')
    missing=[]
    for index in range(8,391):
        address=word(0,0x209be30+index*4)
        if not address: continue
        for i in MODULES:
            if i==3: continue
            o=ovs[i]
            if not o.ramAddress<=address<o.ramAddress+o.ramSize: continue
            if word(i,address+4)&65535!=index: continue
            eu=refs[0].get(0x2090864+index*4,(None,''))[0]
            if eu is None and i in (15,80):
                eu=address-0xb040
            symbol=sy[i].get(eu,'')
            if not symbol.startswith('g_profile_') or eu not in refs[i]:
                missing.append((i,index,symbol));continue
            func=refs[i][eu][0]
            factory=sy[i][func]
            check(word(i,address)==func+(0xb0e0 if i==2 else 0xb040),symbol)
            if symbol not in sources:
                if factory not in sources:
                    missing.append((i,index,factory));continue
                emit(symbol,['.word '+factory]+bytes_as_asm(read(i,address+4,24)))
            registration.append(f'.word {i},{index},{symbol}')
    emit("court_registry",registration)
    emit("court_registration_count",[f".word {len(registration)}"])
    module_descriptors=[]
    linker=(ROOT/'android64/ilp32/init32_modules.ld').read_text().split('  sm64ds_init32_ov100')[0]
    # Keep 32-bit local-static guards away from 64-bit libc++abi's owner
    # word. The cooperative game thread has a separate native guard ABI.
    linker+=('  court_guards : ALIGN(8) { __court_guards_start = .; '
             '*(.data._ZGV* .bss._ZGV*) __court_guards_end = .; }\n')
    asm += ['.section sm64ds_init32.ov002.02108110,"a",@progbits','.word __sinit_ov002_021019d0']
    for i in MODULES:
        key=f'ov{i:03}'
        sections=[]
        for r in rows:
            if r['compiled'] and key in r.get('rom_modules',[]):
                text=(ROOT/r['object']).with_suffix('.s').read_text()
                sections.extend(re.findall(r'\.section\s+sm64ds_init32\.'+key+r'\.(\w+)',text))
        if i==2: sections.append('02108110')
        check(len(set(sections))==len(sections),key)
        module_descriptors.append(f'.word {i},__start_{key},__stop_{key},{len(sections)}')
        linker+=f'  court_{key} : ALIGN(4) {{ __start_{key} = .; KEEP(*(SORT_BY_NAME(sm64ds_init32.{key}.*))) __stop_{key} = .; }}\n'
    emit('court_modules',module_descriptors)
    emit('court_module_count',[f'.word {len(MODULES)}'])
    # Source manifests capture the original shared constructors and destructors.
    aliases={}
    for i in MODULES:
        for path in (arm.parent/'tu_manifest.d'/f'ov{i:03}').glob('*.json'):
            for item in json.loads(path.read_text()).get('undefined_symbol_aliases',[]):
                n,t=item['symbol'],item['canonical_symbol']
                if re.search(r'[CD]1E',n) and t in sources and n not in sources:
                    check(aliases.setdefault(n,t)==t,n)
    aliases['_Z14Vec3_VertAnglePK7Vector3S1_']='Vec3_VertAngle'
    for n,t in aliases.items():
        linker+=f' PROVIDE_HIDDEN({n} = {t});\n'
    for a in [0x208e37c,0x208e380]:
        raw(0,a,a-0x22e0,4)
    raw(0,0x2082714,0x2080608,88)
    raw(0,0x2086f08,0x2084c28,12)
    for a,cn,count in [(0x2092808,0x209ddd0,8),(0x2092810,0x209ddd8,8),(0x2092824,0x209ddec,12)]:
        raw(0,a,cn,count)
    # Module-local pointers are converted to native symbols. ASMC has its own
    # demo handle order and localized OAM lengths. Use the actual pointers
    # from each parent table, never an ARM address in a native data field.
    def locate(i,a):
        if i!=2: return a+0xb040
        if a<0x2108100:return a+0xb0e0
        if a<0x210b958:return a+0xb0e0
        if a<0x210b9a8:return a+0xb100
        if a<0x210cb5c:return a+0xb088
        if a==0x210ce80:return a+0xb080
        if a==0x210d290:return a+0xb050
        if a==0x210d2a0:return a+0xb048
        if a<0x210d378:return a+0xb040
        if a<0x210d954:return a+0xb030
        return a+0xb040
    sy[1] = {int(a,16):n for n,a in re.findall(r"(\S+) kind:\S+ addr:(0x[\da-f]+)",(config(1)/'symbols.txt').read_text())}
    external=set()
    for filename in ['stage-data.S','overlay1-data.S','imported-data.S','title-data.S']:
        external.update(re.findall(r'^\.global (\S+)',(BUILD/filename).read_text(),re.M))
    pending=set(roots)|{'gLinelift2ClpsBlocks','gLinelift2ModelFiles','gLinelift2CollisionFiles'}
    # The lift code names individual fields of the same array. Independent
    # sections can be separated by the linker or by intervening CLPS data.
    for field_addr,table_addr in ((0x2134c34,0x2134c30),(0x2134c38,0x2134c30),(0x2134d1c,0x2134cdc)):
        sub,table=sy[91][field_addr],sy[91][table_addr]
        linker+=f' PROVIDE_HIDDEN({sub} = {table} + {field_addr-table_addr});\n'
        labels.add(sub)
        pending.add(table)
    # Retire ambiguous references recorded by the old first-overlay resolver.
    pending.difference_update({'data_ov009_02113aa0','data_ov010_02112aa8'})
    # Lift CLPS pointers refer to different stage images sharing an address.
    # Each destination must have the actual CLPS header at that address.
    clps={0x21375a4:63,0x21375a8:21,0x21375ac:36,0x2134c50:40,0x2134e5c:47,0x2134e60:45}
    clps.update({0x21374a8+12*k:mod for k,mod in enumerate((2,14,43,45,47,47,36))})
    clps.update({0x2128060:15,0x212806c:15})
    clps.update({0x213502c+12*k:mod for k,mod in enumerate((43,47,47,36,45,45,15))})
    clps.update({0x214e190+12*k:mod for k,mod in enumerate((16,16,15,2,9,9))})
    names={name:(i,a) for i in MODULES for a,name in sy[i].items()}
    destinations={}
    while pending:
        n=min(pending)
        pending.remove(n)
        if n in sources or n in labels or n in external or n not in names:continue
        i,a=names[n]
        if i==9 and (base<=a<0x2112458 or 0x2112b60<=a<0x21138fc):
            linker+=f' PROVIDE_HIDDEN({n} = sm64ds_court_data + {a-base});\n'
            labels.add(n)
            continue
        if not n.startswith(('data_ov','_ZN3OAM','gLinelift2')):continue
        f=min((q for q in sy[i] if q>a),default=starts[i]['bss']+ovs[i].bssSize)
        if a>=starts[i]['bss']:
            emit(n,[f'.zero {f-a}'],'bss')
            continue
        at=destinations.get(n,locate(i,a))
        size=f-a
        # Interior labels can denote components, not array boundaries.
        if i==2 and a==0x20ff0d4:size=2*12  # sign translation vectors
        if i==84 and a==0x213030c:size=10*4  # Piranha death particle X/Z
        # Two ambiguous interior labels split the four fx32 Goomba heights.
        if i==84 and a==0x2130208:size=4*4
        if i==102 and a==0x214e188:size=6*12  # SimpleBgAssets
        if i==91 and a==0x2135024:size=7*12  # SimpleLiftAssets
        if i==79 and a==0x2128058:size=2*12  # fortress walls
        if i==98 and a==0x213c380:size=2*12  # ArrowSignAssets
        if i==2 and a==0x21098e8:size=2*12  # box and star switches
        if i==95 and a==0x21374a0:size=7*12  # SeesawAssets, including the battlefield bridge
        if i==91 and a==0x2134c30:size=3*12
        if i==91 and a==0x2134cdc:size=3*0x78
        if i==63 and a==0x211e7e0:size=0x40
        if i==2 and a==0x2108ab0:size=3*12  # BigBrickBlockAssets[3]
        # Next vtable's RTTI word is before its address point. The native
        # compiler owns that vtable, so do not append its header to this array.
        if i==2 and a in (0x210c174,0x210b498,0x210c29c):
            size={0x210c174:0x48,0x210b498:0x2c,0x210c29c:0x28}[a]
        if i==2 and a in (0x210bd24,0x210bcf0):
            size=56 if a==0x210bd24 else 52
        if i==2 and a==0x210d2a0:size=24
        if i==2 and a==0x210d290:size=8
        if i==2 and a==0x210ce80:size=8
        if i==2 and a==0x210d5d0:size=40
        if i==2 and a==0x210d954:size=32
        body=[]
        cursor=0
        for q,(t,module) in sorted(refs[i].items()):
            if not a<=q<a+size:continue
            check(q+4<=a+size and (q-a)%4==0,n)
            if q in clps:
                addr=word(i,at+q-a)
                owner=clps[q]
                tag,skip,count=struct.unpack('<4sHH',read(owner,addr,8))
                check(tag==b'CLPS' and skip==8 and addr==t+(0xb030 if owner==2 else 0xb040),f'lift collision {q:x}')
                label=f'lift_clps_{q:x}'
                emit(label,bytes_as_asm(read(owner,addr,8+8*count)))
                body+=bytes_as_asm(read(i,at+cursor,q-a-cursor))
                body.append('.word '+label)
                cursor=q-a+4
                continue
            j=int(re.search(r'\d+',module)[0]) if module!='main' else 0
            if module.startswith("overlays(") and i in map(int,re.findall(r'\d+',module)):
                j=i
            sym=sy[j][t]
            v=word(i,at+q-a)
            if j==2 and 0x210b600<=t<0x210be30 and 0x210b980<=a<0x210be30:
                check(0x2116600<=v<0x2117000 and destinations.setdefault(sym,v)==v,n)
            elif j==2 and 0x2110b00<=t<0x2111110 and 0x210bcf0<=a<=0x210bd24:
                check(0x211bb00<=v<0x211c180 and destinations.setdefault(sym,v)==v,n)
            else:
                check(v==locate(j,t) or (j==1 and v==t+0xb240),f'bad ptr {n}+{q-a:x} -> {sym} {v:x}')
            pending.add(sym)
            body+=bytes_as_asm(read(i,at+cursor,q-a-cursor))
            body.append('.word '+sym)
            cursor=q-a+4
        body+=bytes_as_asm(read(i,at+cursor,size-cursor))
        emit(n,body)
    (BUILD/'court-init.ld').write_text(linker+'}\nINSERT AFTER .rodata;\n')
    (BUILD/'court-registration.json').write_text(json.dumps(dict(registered=registration,unavailable=missing,modules=module_descriptors),indent=2))
    (BUILD/'court-data.S').write_text('\n'.join(asm)+'\n',encoding='utf-8')
    return len(labels)
