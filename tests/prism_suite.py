#!/usr/bin/env python3
"""Reproduce isolated release checks. No writes to the installed application.
The manually timed A-B-B-A measurements and recordings run separately."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
TESTS = ROOT / 'tests'
FLAGS = {'monitor', 'second', 'rootfs', 'browser_rootfs', 'scheme', 'scale',
         'text_scale', 'display_scale', 'gsk', 'rounds', 'arenas', 'layout_probe',
         'minimal_services', 'blur', 'native_gl', 'no_dock', 'names', 'detail',
         'dense', 'stock', 'x11', 'renderer_debug', 'counters', 'wall'}

def read(path):
    return json.loads(path.read_bytes())

def digest(path):
    with path.open('rb') as f:
        return hashlib.file_digest(f,'sha256').hexdigest()

def trials(cfg):
    matrix = read(TESTS/'prism_cases.json')
    variant = 'prism-'+cfg.build
    manifest = digest(ROOT/'build/variants'/variant/'checksums.json')
    current = digest(ROOT/'build/desktop-widgets-next@local/checksums.json')
    if manifest != current:
        raise ValueError('Archived test build differs from the current build')
    wall = digest(cfg.wall)
    for section in cfg.group:
        for label, record in matrix[section].items():
            key = label.replace('@', cfg.build)
            if cfg.select and not any(key.startswith(prefix) for prefix in cfg.select):
                continue
            name = 'prism-'+key+cfg.suffix
            case = record.pop('case')
            timeout = record.pop('timeout', 220)
            if not re.fullmatch('[a-z0-9_]+',case) or not re.fullmatch('[a-z0-9-]+',name):
                raise ValueError(name)
            if not 1 <= timeout <= 1500 or record.keys()-FLAGS:
                raise ValueError(name)
            expected = dict(build_manifest=manifest, case=case, name=name, variant=variant, **record)
            expected['wall'] = wall if 'wall' in record else None
            args = [sys.executable, '-B', str(TESTS/'session.py'), '--case', case,
                    '--name', name, '--variant', variant, '--timeout', str(timeout)]
            for k,v in sorted(record.items()):
                if k.endswith('rootfs'):
                    if not re.fullmatch('build/guests/[a-z0-9]+/root', v):
                        raise ValueError(v)
                args.append('--'+k.replace('_','-'))
                if k == 'wall':
                    args.append(str(cfg.wall))
                elif v is not True:
                    args.append(str(v))
            yield name,expected,args

def main():
    p = argparse.ArgumentParser()
    p.add_argument('build',type=str)
    p.add_argument('group',nargs='+',choices=['guest','host','light','solo','screens'])
    p.add_argument('--wall',type=Path,required=True)
    p.add_argument('--select',nargs='+',help='Case name prefix, for example display or agenda')
    p.add_argument('--suffix',default='',help='A unique suffix for another run')
    p.add_argument('--run',action='store_true',help='Run the listed isolated sessions')
    p.add_argument('--resume',action='store_true',help='Preserve all existing results and report failed or incomplete attempts')
    cfg = p.parse_args()
    if not re.fullmatch('[a-z0-9]+',cfg.build) or not re.fullmatch('(?:-[a-z0-9-]+)?',cfg.suffix):
        p.error('Supply a short build ID and an optional dash-prefixed suffix')
    cfg.wall = cfg.wall.resolve(strict=True)
    cases = list(trials(cfg))
    if not cases or len({item[0] for item in cases}) != len(cases):
        p.error('Empty or duplicate case list')
    failed=[]
    pending=[]
    for name,expected,args in cases:
        path=ROOT/'evidence'/name
        if path.exists() and cfg.resume:
            env = read(path/'environment.json') if (path/'environment.json').is_file() else {}
            if any(env.get(k)!=val for k,val in expected.items()) or not (path/'run.json').exists():
                failed.append((name,'incomplete or mismatched environment'))
            elif not read(path/'run.json')['passed']:
                failed.append((name,'original failure'))
            continue
        if path.exists() or path.is_symlink():
            p.error(f'{name} exists, use --resume or a unique --suffix')
        pending.append((name,args))
    print(len(cases),'checks,',len(pending),'pending',flush=True)
    for i,(name,args) in enumerate(pending,1):
        print(f'[{i}/{len(pending)}]',name,flush=True)
        if cfg.run:
            status = subprocess.run(args,cwd=ROOT).returncode
            if status:
                failed.append((name,status))
                print('FAILED',name,status,flush=True)
                if status<0 or status in (130,137,143):
                    break
    if failed:
        print('Review:',failed,flush=True)
        return 1
    return 0

if __name__=='__main__':
    sys.exit(main())
