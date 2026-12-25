"""Check linked section sizes against gameplay consumers, in bytes."""
import re

TABLES = {
    **{f'data_ov015_{0x2114534+i:08x}':24-i for i in (0,4,8)},
    **{f'data_ov098_{0x213bf60+i:08x}':48-i for i in (0,4,8)},
    # Keronpa idle and spit bone tracks, plus the separate pulse curves.
    'data_ov070_021227d8':100*4, 'data_ov070_02122968':101*4,
    'data_ov070_021226bc':71*4, 'data_ov070_0212262c':71*2,
    'data_ov070_0212259c':2*36, 'data_ov070_021225e4':2*36,
    'data_ov070_02122404':100*4, 'data_ov070_021222e8':71*4,
    # Picture grid, environment matrix, texture handles and WaveParams.
    'data_ov080_02127714':7, 'data_ov080_0212771c':16*4,
    'data_ov080_0212775c':19*4, 'data_ov080_021277a8':14*20,
    'data_ov080_02127834':20,
    'data_ov080_02128688':20, 'data_ov080_0212869c':19*24-20,
    **{f'data_ov071_{a:08x}':8 for a in range(0x2122e74,0x2122e94,8)},
    'data_ov002_0210abb8':5*2, 'data_ov002_02110a48':5*4,
    # Level-specific resource arrays, including labels split by the original disassembly.
    'data_ov022_02113cc8':12, 'data_ov022_02113da4':12, 'data_ov025_02113814':24,
    'data_ov027_02112ca4':12, 'data_ov027_021138f4':0x34, 'data_ov027_02113a1c':9*12,
    'data_ov034_0211389c':20, 'data_ov034_021138b0':20, 'data_ov043_02112418':12,
    'data_ov047_02112508':5*12, 'data_ov060_02119564':10*12, 'data_ov060_0211a980':10*4,
    'data_ov060_02119294':72, 'data_ov060_02119296':70, 'data_ov065_0211c0d0':64,
    'data_ov065_0211cfd0':24, 'data_ov065_0211d194':24, 'data_ov065_0211d35c':24,
    'data_ov073_021231bc':36, 'data_ov074_02122f34':156, 'data_ov074_02122e5c':28,
    'data_ov018_02112c04':8, 'data_ov018_02112c0c':8,
    'data_ov019_0211277c':12, 'data_ov019_02112788':28,
    'data_ov002_020ff01c':4*2,  # attacker-specific knockback
    'data_ov002_020ff040':16, 'data_ov002_020ff050':16,
    'data_ov002_020ff078':6*4,  # coin friction by floor class
    'data_ov002_020ff0d0':2*2,
    'data_ov002_0210ca0c':3*4,  # countdown from 3 to 1
    **{f'data_ov002_{a:08x}':5*4 for a in (0x2100320,0x2100334,0x2100348)},
    'data_ov063_0211e26c':4,
    'data_ov063_0211e270':3*4,
    'data_ov063_0211e27c':4*4, 'data_ov063_0211e28c':4*4,
    'data_ov079_021275dc':2*4, 'data_ov079_021275e4':2*4,
    'data_ov079_02127bf0':2*4,
    'data_ov091_02135024':7*12, 'data_ov095_021374a0':7*12,
    'data_ov002_020ff0d4': 2*12,  # two Vector3 translations
    'data_ov002_0210b498': 11*4,  # positional sound indices
    'data_ov002_0210c080': 7*12,  # sound object rows
    'data_ov084_02130204': 4,
    **{f'data_ov084_{a:08x}':4*4 for a in range(0x2130208,0x2130269,16)},
    **{f'data_ov084_{a:08x}':10*4 for a in (0x213029c,0x21302c4,0x213030c,0x2130334)},
}

def check_tables(text, assembly):
    sizes={n:int(k,16) for k,n in re.findall(
        r'^[ \t]*\w+\s+\w+\s+([0-9a-f]+)\s+\d+[ \t]+.*?court-data\.o:\(\.\w+\.court_(\w+)\)',text,re.M)}
    errors=[f'{n}: need {length}, linked {sizes.get(n)}'
            for n,length in TABLES.items() if sizes.get(n,0)<length]
    # LoadTexture and the scene reset share a loaded flag inside each
    # material record. These two labels must alias the same allocation.
    material={name:int(addr,16) for addr,name in re.findall(
        r'^[ \t]*([0-9a-f]+)\s+\w+\s+\w+\s+\d+[ \t]+(data_ov080_021286(?:88|9c))$',text,re.M)}
    if material.get('data_ov080_0212869c') != material.get('data_ov080_02128688',0)+20:
        errors.append('Picture material flags must start at record offset 20')
    # Each direct member callback starts with a relocated method and
    # includes a second 32-bit word for the object pointer adjustment.
    methods=set(re.findall(r'\.text\.(_ZN\w+)\)',text))
    callbacks={name for name,method in re.findall(
        r'^(data_ov\d+_[0-9a-f]+):\n\.word (_ZN\w+)$',assembly,re.M)
        if method in methods}
    for name in sorted(callbacks):
        if sizes.get(name,0)<8:
            errors.append(f'{name}: truncated member callback, need 8 bytes')
    # An empty callback aliases the next function in the linked worker.
    for name in re.findall(
            r'^[ \t]*\w+[ \t]+\w+[ \t]+0[ \t]+\d+[ \t]+.*?[/\\](d_a[^/\\ ]+\.o:\(\.text\.[^)]+\))',
            text, re.M):
        errors.append(f'Empty actor function: {name}')
    # Read CLPS headers in the generated source, then independently
    # verify the final linker allocated every declared 8-byte surface.
    headers=re.findall(r'^\.section \.\w+\.court_(\w+),[^\n]+\n(?:(?!\.section).)*?^\w+:\n\.byte (67,76,80,83,.*?$)',assembly,re.M|re.S)
    if not headers:
        errors.append('No CLPS headers found')
    for name,row in headers:
        head=bytes(map(int,row.split(',')))
        length=8+8*int.from_bytes(head[6:8],'little')
        if len(head)<8 or head[4:6]!=b'\x08\x00' or sizes.get(name,0)<length:
            errors.append(f'{name}: CLPS need {length}, linked {sizes.get(name)}')
    if errors:
        raise ValueError('Incomplete actor tables: '+', '.join(errors))
    return len(set(TABLES)|callbacks)+len(headers)
