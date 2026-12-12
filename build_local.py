"""Build a private GirdeniaDS test APK from a prepared checkout."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('work', type=Path)
parser.add_argument('rom', type=Path)
parser.add_argument('--from-phase', choices=['assets','engine','link','court','apk'], default='assets')
args = parser.parse_args()
rom = args.rom.resolve()
root = args.work.resolve() / 'port-src'
os.chdir(root)
os.environ['PYTHONUTF8'] = '1'
sys.path.insert(0, str(root / 'android64/ilp32'))
from prepare_boot_data import ROM_SHA256
if hashlib.sha256(rom.read_bytes()).hexdigest() != ROM_SHA256:
    sys.exit('Expected ASMC revision 0')
b = Path('android64/build/ilp32')
b.mkdir(parents=True, exist_ok=True)
ndk = Path(os.environ['ANDROID_NDK_HOME'])
clang = ndk / 'toolchains/llvm/prebuilt/windows-x86_64/bin/clang++.exe'


def run(script, *params, inventory=False):
    print('Building', script, flush=True)
    report = b / 'full-native-compile.json'
    if inventory and report.exists():
        report.replace(b / 'previous-inventory.json')
    p = subprocess.run([sys.executable, 'android64/'+script+'.py', *params])
    if p.returncode:
        if inventory and p.returncode == 1 and (b/'full-native-compile.json').exists():
            rows = json.loads((b/'full-native-compile.json').read_text())['results']
            if len(rows)==1436 and sum(bool(r['compiled']) for r in rows)>=1300:
                print('Partial inventory. The final linker checks all required symbols.')
                return
        p.check_returncode()


def il(script,*params,**kwargs):
    run('ilp32/'+script,*params,**kwargs)


def assets():
    run('build')
    run('prepare_ique',rom,'--output','android64/build/ique-assets')
    run('build_graphics')
    run('build_graphics','--rgdds')
    il('prepare_engine_handles')
    il('map_ique_arm9',rom)
    il('map_ique_arm9',rom,'--explore-single-reference')
    for name in ['boot_data','native_assets','dispatch_tables','overlay_catalog',
                 'overlay1_data','audio_catalog','title_items','title_main_data']:
        il('prepare_'+name,rom)
    for name in ['archive_data','message_ique']:
        il('prepare_'+name,'--rom',rom)
    il('prepare_audio_externalize')
    il('prepare_title_text')
    import effect_index
    import ndspy.rom
    effect_index.generate_effects(ndspy.rom.NintendoDSRom(rom.read_bytes()))


def engine():
    il('compile','--source-list','manifests/engine.txt','--mmio','native',
       '--initializers','modules','--report',b/'full-native-compile.json',inventory=True)


def link():
    il('prepare_engine_data',rom)
    il('prepare_startup_data','--rom',rom)
    il('prepare_title_data',rom)
    il('prepare_title_runtime')
    subprocess.run([clang,'--target=aarch64-linux-android30','-std=c++17','-O2',
                    '-fno-strict-aliasing','-fms-extensions','-DPORT_ROM_CLEAN',
                    '-ffunction-sections','-fdata-sections','-I','port/ntr/include',
                    '-I','port','-c','port/ntr/rt.cpp','-o',b/'boot-rt.o'],check=True)
    il('link_engine','--inventory',b/'full-native-compile.json','--rom',rom)


def court():
    il('compile','--source-list','manifests/court.txt','--mmio','native',
       '--initializers','modules','--report',b/'court-units.json')
    il('build_court',rom)


def apk():
    run('build_apk')


phases = [assets, engine, link, court, apk]
for phase in phases[[f.__name__ for f in phases].index(args.from_phase):]:
    phase()

