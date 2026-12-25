"""Link the native courtyard worker on top of the title engine inventory."""
import os
import argparse, hashlib, json, re, subprocess, sys
from pathlib import Path
from compile import BUILD,ROOT,NDK
from prepare_boot_data import ROM_SHA256
from court_data import MODULES,generate,check
from audit_stage_link import make_data

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument("rom",type=Path)
    parser.add_argument('--fast',action='store_true')
    args=parser.parse_args()
    blob=args.rom.read_bytes()
    check(hashlib.sha256(blob).hexdigest()==ROM_SHA256,"Unexpected ROM")
    sys.path.insert(0,str(ROOT.parent/"ndspy"))
    import ndspy.rom
    rom=ndspy.rom.NintendoDSRom(blob)
    # Use the mixer tables from this cartridge at runtime. No samples or
    # ARM7 data are copied into the APK.
    import struct, zlib
    arm7=struct.unpack_from("<I",blob,0x30)[0]
    tables=rom.arm7[0xdacc:0xdaef]
    check(sorted(tables[:16])==list(range(16)) and len(tables)==35,"ARM7 audio tables")
    (BUILD/"audio-tables.h").write_text(
        f"constexpr unsigned tableOffset={arm7+0xdacc}u, tableCrc={zlib.crc32(tables)}u;\n")
    rows=json.loads((BUILD/'engine-source-inventory.json').read_text())['results']
    units=json.loads((BUILD/'court-units.json').read_text())['results']
    expansion=BUILD/'course-units.json'
    subprocess.run([sys.executable,'android64/ilp32/compile.py',
        *['decomp/src/game/actors/d_a_'+n+'.cpp' for n in ('obj_sm_lift','gmch','pg_rcer','donketu','ots','kuri_king','kpa','obj_fl_ukiyuka','mky','propeller_heyho')],
        '--mmio','native','--initializers','modules','--report',expansion],
        env=dict(os.environ,RGDDS_DUAL_STICK='1'),cwd=ROOT,check=True)
    units+=json.loads(expansion.read_text())['results']
    check(all(r['compiled'] for r in units),'Compile courtyard sources first')
    additions={r['source']:r for r in units if Path(r['source']).parts[0]=='decomp'}
    superseded=[Path(r['object']).as_posix() for r in rows if r['compiled'] and r['source'] in additions]
    superseded.extend(Path(r['object']).as_posix() for r in json.loads((BUILD/'entry-compile.json').read_text())['results']
                      if Path(r['source']).name=='game_frame_native.cpp')
    rows=[additions.get(r['source'],r) for r in rows]
    make_data(rom,rows)
    roots=BUILD/'court-roots.json'
    generate(rom,rows,json.loads(roots.read_text()) if roots.exists() else [])
    unit=next(r for r in units if Path(r['source']).name=='court_runtime.cpp')
    check(unit['compiled'],'Compile court_runtime.cpp first')
    tools=NDK/'toolchains/llvm/prebuilt/windows-x86_64/bin'
    base='android64/build/ilp32/'
    extra=[Path(r['object']).as_posix() for r in units]
    for name in ("sdat","mixer","sseq"):
        obj=base+'audio-'+name+'.o'
        subprocess.run([tools/'clang++.exe','--target=aarch64-linux-android30','-std=c++17','-O2',
                        '-fno-strict-aliasing','-DNTR_RGDDS','-ffunction-sections','-fdata-sections',
                        '-c','port/hal/sdat/'+name+'.cpp','-o',obj],cwd=ROOT,check=True)
        extra.append(obj)
    for name in ('court-data','stage-data'):
        subprocess.run([tools/'clang++.exe','--target=aarch64-linux-android30','-c',base+name+'.S',
                        '-o',base+name+'.o'],cwd=ROOT,check=True)
        extra.append(base+name+'.o')
    rsp=(BUILD/'engine-link.rsp').read_text(encoding='utf-16')
    audio_report=BUILD/'audio-bridge-compile.json'
    subprocess.run([sys.executable,'android64/ilp32/compile.py','android64/ilp32/game_audio.cpp',
                    '--mmio','native','--initializers','modules','--report',audio_report],cwd=ROOT,check=True)
    bridge=Path(json.loads(audio_report.read_text())['results'][0]['object']).as_posix()
    rsp,n=re.subn(r'android64/build/ilp32/game_audio-[\da-f]+\.o',bridge,rsp)
    check(n==1,'sound bridge replacement')
    check(rsp.count('android64/build/graphics/graphics-')==10,'graphics inventory')
    rsp=rsp.replace('android64/build/graphics/graphics-','android64/build/graphics-wide/graphics-')
    subprocess.run([tools/'clang++.exe','--target=aarch64-linux-android30','-std=c++17','-O2',
                    '-fno-strict-aliasing','-fms-extensions','-DPORT_ROM_CLEAN','-DNTR_RGDDS',
                    '-ffunction-sections','-fdata-sections','-I','port/ntr/include','-I','port',
                    '-c','port/ntr/ppu_sub.cpp','-o',base+'wide-ppu.o'],cwd=ROOT,check=True)
    rsp=rsp.replace(base+'engine-ppu_sub.o',base+'wide-ppu.o')
    # All the player and camera views must address the stage's live records.
    for offset in (4,6,8,10,12,14,16,17,19,20,22):
        rsp+=f'\n"--defsym=data_{0x0209f498+offset:08x}=data_0209f498+{offset}"\n'
    # Both moving mesh variants read these interior addresses after a
    # local-space raycast. The fallback BSS symbols point at unrelated zeros.
    for offset in (0x10, 0x54):  # dBgPi base, lineEnd
        rsp+=f'\n"--defsym=data_{0x020a0d0c+offset:08x}=data_020a0d0c+{offset}"\n'
    for path in superseded:
        rsp=rsp.replace('"'+path+'"','')
    subprocess.run([tools/'clang++.exe','--target=aarch64-linux-android30','-std=c++17','-O2',
                    '-c','android64/ilp32/court_guard.cpp','-o',base+'court-guard.o'],cwd=ROOT,check=True)
    extra.append(base+'court-guard.o')
    rsp+='\n"--wrap=func_0201226c"\n"--wrap=func_02012194"\n'
    for operation in ['acquire','release','abort']:
        rsp+='\n"--wrap=__cxa_guard_'+operation+'"\n'
    for src,output,debug in [('engine_host','court-host','SM64DS_COURT_TRACE'),
                             ('native_backup','court-backup',None),
                             ('native_audio','court-audio','SM64DS_AUDIO_TRACE'),
                             ('native_display','court-display','SM64DS_FAST_DIAGNOSTIC')]:
        subprocess.run([tools/'clang++.exe','--target=aarch64-linux-android30','-std=c++17','-O2',
                        '-DSM64DS_COURT','-DNTR_RGDDS', *(['-D'+debug] if args.fast and debug else []),
                        '-I','port/ntr/include','-c','android64/ilp32/'+src+'.cpp',
                        '-o',base+output+'.o'],cwd=ROOT,check=True)
        rsp=rsp.replace(base+src+'.cpp.o',base+output+'.o')
    if args.fast:
        rsp+='\n"--wrap=LoadFile"\n"--wrap=func_02046590"\n'
    check(rsp.count(base+'sm64ds-native-engine')==1,'output')
    rsp=rsp.replace('engine.map','court.map').replace(base+'sm64ds-native-engine',base+'sm64ds-court')
    rsp=rsp.replace('android64/ilp32/init32_modules.ld',base+'court-init.ld')
    rsp,n=re.subn(r'"[^"]*/game_overlays-[\da-f]+\.o"','',rsp)
    check(n==1,'runtime replacement')
    for row in rows:
        if not row['compiled'] or not any(f'ov{i:03}' in row['rom_modules'] for i in MODULES):continue
        if 'ov003' in row['rom_modules'] and Path(row['source']).name!='d_s_star_sel_methods.cpp': continue
        path=Path(row['object']).as_posix()
        if '"'+path+'"' in rsp:
            rsp=rsp.replace('"'+path+'"','')
            if path not in extra: extra.append(path)
    rsp=rsp.replace('"--start-lib"', ''.join('"'+p+'"\n' for p in extra)+'"--start-lib"')
    # Only the RG DDS game gets these overlay units. The original
    # stage/engine manifests stay usable for the unmodified check builds.
    control_report=BUILD/'controls-compile.json'
    subprocess.run([sys.executable,'android64/ilp32/compile.py',
                    'decomp/src/game/stages/d_s_stage_methods.cpp','decomp/src/engine/view/d_camera.cpp',
                    'decomp/src/ui/hud/d_map.cpp','decomp/src/game/player/d_a_ply_methods.cpp',
                    'decomp/src/Message.cpp','decomp/src/runtime/actor/d_actor.cpp',
                    'android64/ilp32/game_frame_native.cpp','decomp/src/ui/menus/unit020bd9e4.cpp',
                    'decomp/src/game/actors/d_a_coin.cpp',
                    'decomp/src/game/actors/d_a_trs.cpp',
                    'decomp/src/game/actors/d_a_obj_rc_guruguru.cpp',
                    'decomp/src/game/actors/d_a_krpa.cpp',
                    'decomp/src/game/actors/d_a_jango.cpp',
                    'decomp/src/game/actors/d_a_obj_fl_koma_u.cpp',
                    'decomp/src/game/actors/d_a_obj_kurumajiku.cpp',
                    'decomp/src/game/actors/d_a_tree.cpp',
                    'decomp/src/game/actors/d_a_obj_bk_lift.cpp',
                    'decomp/src/game/actors/d_a_obj_bk_kabe.cpp',
                    'decomp/src/game/actors/d_a_obj_bk_botaosi.cpp',
                    'decomp/src/game/actors/d_a_obj_tatefuda.cpp',
                    'decomp/src/game/actors/d_a_obj_fall_block.cpp',
                    'decomp/src/game/actors/d_a_obj_pushblock.cpp',
                    'decomp/src/game/actors/d_a_set_se.cpp','decomp/src/game/actors/d_a_sound_obj.cpp',
                    '--mmio','native','--initializers','modules','--report',control_report],
                   env=dict(os.environ,RGDDS_DUAL_STICK='1'),cwd=ROOT,check=True)
    for row in json.loads(control_report.read_text())['results']:
        stem=Path(row['source']).stem
        rsp,n=re.subn(base+stem+r'-[\da-f]+\.o',Path(row['object']).as_posix(),rsp)
        check(n==1,stem+' controls replacement')
    (BUILD/'court.rsp').write_text(rsp,encoding='utf-16')
    result=subprocess.run([tools/'ld.lld.exe','@'+base+'court.rsp'],cwd=ROOT,capture_output=True,encoding="utf-8",errors="replace")
    log=result.stdout+result.stderr
    (BUILD/'court.log').write_text(log,encoding='utf-8')
    missing=sorted(set(re.findall(r"undefined (?:hidden )?symbol: (\S+)",log)))
    if missing:
        previous=set(json.loads(roots.read_text()) if roots.exists() else [])
        updated=previous|{n for n in missing if n.startswith(('data_ov','_ZN3OAM'))}
        if updated!=previous:
            roots.write_text(json.dumps(sorted(updated)))
            return main()
    report=dict(binary=base+'sm64ds-court',linked=not result.returncode,missing=missing,fast=args.fast)
    if not result.returncode:
        from check_actor_tables import check_tables
        report['checked_tables']=check_tables((BUILD/'court.map').read_text(),(BUILD/'court-data.S').read_text())
        report['sha256']=hashlib.sha256((BUILD/'sm64ds-court').read_bytes()).hexdigest()
    (BUILD/'court-build.json').write_text(json.dumps(report,indent=2))
    print('missing',len(missing),log[:240],report.get('sha256',''))
    return result.returncode

if __name__=='__main__':
    raise SystemExit(main())
