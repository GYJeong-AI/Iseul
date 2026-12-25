#!/usr/bin/env python3
"""Build a self-contained user install, never write to the source profile."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

if __package__:
    from . import release_inputs
else:
    import release_inputs

ROOT=Path(__file__).resolve().parents[1]
UUID=json.loads((ROOT/'metadata.json').read_text())['uuid']
BUILD=ROOT/'build'
TARGET=BUILD/UUID

def run(args,**opts):
    subprocess.run([str(x) for x in args],cwd=ROOT,check=True,**opts)

def scoped_css(css):
    # Shell loads the extension's stylesheet before enable(), even if Next
    # remains dormant while another desktop owns the panel. No rule may
    # target a stock actor or a legacy-only class on its own.
    clean=re.sub(r'/\*.*?\*/','',css,flags=re.S)
    for block in re.findall(r'([^{}]+){',clean):
        for selector in block.split(','):
            if '.dwn-' not in selector or '.dw-' in selector:
                raise ValueError("Unscoped Shell selector: "+selector.strip())
    return css

def planner_env():
    # The same locked crates may be in a registry cache or an exported
    # source tree. Panic locations must not disclose the builder's path.
    data=json.loads(subprocess.check_output(['cargo','metadata','--format-version','1',
        '--offline','--locked','--manifest-path','planner/Cargo.toml'],cwd=ROOT))
    roots=sorted({str(Path(p["manifest_path"]).parents[1]) for p in data["packages"] if p["source"]})
    env=os.environ.copy()
    flags=env.get("CARGO_ENCODED_RUSTFLAGS")
    if flags is None:flags="\x1f".join(env.get('RUSTFLAGS','').split())
    extra=['--remap-path-prefix='+folder+'=/desktop-widgets/vendor' for folder in roots]
    env['CARGO_ENCODED_RUSTFLAGS']='\x1f'.join(([flags] if flags else [])+extra)
    return env

def build(output, terminal=True, media=True):
    for folder in release_inputs.RUNTIME_DIRS:
        shutil.copytree(ROOT/folder,output/folder,ignore=shutil.ignore_patterns(
            '*.compiled','__pycache__','*.pyc','*.ts','*.so','*.log','*.tmp'))
    for source in ('metadata.json','extension.js','prefs.js','LICENSE','THIRD_PARTY_NOTICES.md'):
        shutil.copy2(ROOT/source,output/source)
    (output/'stylesheet.css').write_text(scoped_css('\n'.join((output/name).read_text() for name in
        ['platform/native.css','shell/board.css'])))
    run(['tsc','--project','tsconfig.json','--outDir',output/'shell'])
    run(['cargo','build','--release','--locked','--offline','--manifest-path','engine/Cargo.toml'])
    shutil.copy2(ROOT/'engine/target/release/dw-engine',output/'dw-engine')
    run(['cargo','build','--release','--locked','--offline','--manifest-path','planner/Cargo.toml'],env=planner_env())
    shutil.copy2(ROOT/'planner/target/release/dw-tasks',output/'dw-tasks')
    shutil.copy2(ROOT/'planner/NOTICES.txt',output/'dw-tasks-LICENSES.txt')
    if media:
        run(['cargo','build','--release','--locked','--offline','--manifest-path','media/Cargo.toml'])
        shutil.copy2(ROOT/'media/target/release/dw-media',output/'dw-media')
    # Roots use non-negative distances. errno is unused. Allow inline
    # hardware sqrt to avoid the host libm's newer versioned sqrtf symbol.
    run(['cc','-O3','-fno-math-errno','-Wall','-Wextra','-Werror','-shared','-fPIC','-o',
         output/'studio/optics.so','studio/optics.c','-lm','-Wl,-z,relro,-z,now'])
    if terminal:
        run([sys.executable,'-B','platform/terminal/build.py',output/'platform/terminal/compact.so'])
    for path in ('schemas','resources/v41'):
        run(['glib-compile-schemas','--strict',output/path])
    for source in output.rglob("*.js"):
        run(['node','--check',source])
    for source in output.rglob("*.py"):
        compile(source.read_text(),str(source),'exec')
    checks={str(p.relative_to(output)):hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(output.rglob('*')) if p.is_file()}
    (output/'checksums.json').write_text(json.dumps(checks,sort_keys=True,indent=2)+'\n')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--no-terminal-module',action='store_true')
    parser.add_argument('--without-native-media',action='store_true',
                        help='Use the GStreamer GI fallback when development headers are unavailable')
    args=parser.parse_args()
    BUILD.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=BUILD) as staging:
        stage=Path(staging)/UUID
        before=release_inputs.fingerprint(ROOT)
        build(stage,not args.no_terminal_module,not args.without_native_media)
        runtime=hashlib.sha256((stage/'checksums.json').read_bytes()).hexdigest()
        stamp=release_inputs.stamp(ROOT,runtime)
        if stamp["source"]!=before:
            raise RuntimeError("Build inputs changed during compilation")
        receipt=Path(staging)/release_inputs.RECEIPT
        receipt.write_text(json.dumps(stamp,sort_keys=True)+'\n')
        saved=Path(staging)/'old'
        if TARGET.exists():
            TARGET.rename(saved)
        try:
            stage.rename(TARGET)
        except BaseException:
            if saved.exists():
                saved.rename(TARGET)
            raise
        receipt.replace(BUILD/release_inputs.RECEIPT)
    print('Build:',TARGET)
