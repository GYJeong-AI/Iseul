#!/usr/bin/python3
"""Exercise user deployment inside a private software root and disposable HOME."""
import argparse,hashlib,json,os,shutil,subprocess,tempfile,re
from pathlib import Path
from session import workstation,BASE,NEW,OLD

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--rootfs',type=Path)
    parser.add_argument('--extra',type=Path)
    parser.add_argument('--name',required=True)
    parser.add_argument('--package',type=Path)
    parser.add_argument('--prior',type=Path,help='Verified pre-rename runtime below project root')
    args=parser.parse_args()
    if not re.fullmatch('[a-z0-9-]+',args.name):raise ValueError('Unsafe result name')
    dest=BASE/'evidence'/args.name
    dest.mkdir(parents=False,exist_ok=False)
    with tempfile.TemporaryDirectory(prefix='dwn-release-') as td:
        temp=Path(td)
        for part in ('data','user','runtime','config','cache','state'):
            (temp/part).mkdir(mode=0o700)
        guest=workstation(temp,args)
        if args.extra:
            # Mirror the two signed Debian cairo package payloads, as a
            # read-only overlay. The real base stays immutable.
            assert args.rootfs
            lib=Path('usr/lib/python3/dist-packages')
            source=args.extra.resolve()/lib
            target='/'+str(lib)
            assert (args.rootfs/lib/'gi').is_dir() and source.is_dir()
            merged=temp/'python-guest'
            shutil.copytree(args.rootfs/lib,merged,symlinks=True)
            shutil.copytree(source,merged,symlinks=True,dirs_exist_ok=True)
            guest+=['--ro-bind',str(merged),target]
        env=dict(PATH='/usr/bin:/bin',XDG_RUNTIME_DIR=str(temp/'runtime'),
            HOME=str(temp/'user'),XDG_DATA_HOME=str(temp/'data'),XDG_CONFIG_HOME=str(temp/'config'),
            XDG_CACHE_HOME=str(temp/'cache'),XDG_STATE_HOME=str(temp/'state'),GSETTINGS_BACKEND='memory',
            LANG='C.UTF-8',LC_ALL='C.UTF-8',PYTHONDONTWRITEBYTECODE='1')
        entry=temp/'data/applications/io.github.desktopwidgets.Next.desktop'
        folder=temp/'data/gnome-shell/extensions'
        old=folder/OLD/'sentinel'
        old.parent.mkdir(parents=True)
        old.write_bytes(b'original')
        notes=temp/'data/desktop-widgets-next/tasks.json'
        notes.parent.mkdir()
        notes.write_bytes(b'do not change')
        tool=BASE/'manage.py'
        if args.package:
            package=args.package.resolve(strict=True)
            sub=package.relative_to(BASE)
            if any(k in sub.parts for k in ('..','.')):raise ValueError('Unknown package')
            tool=package/'manage.py'
        if guest:
            tool=Path('/tmp/dwn-source')/tool.relative_to(BASE)
        info={}
        sequence=[('doctor','doctor'),('install','install'),('second','install'),
                ('same','update'),('status','status'),('remove','remove'),('rollback','rollback'),
                ('recovery','recover'),('uninstall','remove')]
        snapshots={}
        markers={notes:notes.read_bytes(),old:old.read_bytes()}
        if args.prior:
            previous=args.prior.resolve(strict=True)
            expected=hashlib.sha256((previous/'checksums.json').read_bytes()).hexdigest()
            relative=previous.relative_to(BASE)
            previous=Path('/tmp/dwn-source')/relative if guest else previous
            sequence.extend([('previous','install'),('upgrade','update'),('back','rollback'),
                             ('repeat','update'),('final','remove')])
            for name,payload in [('positions.json',b'{"calendar":{"x":0.4,"y":0.22}}'),
                                 ('backup.json',b'{"saved":true}')]:
                path=notes.parent/name
                path.write_bytes(payload)
                markers[path]=payload
        for label,action in sequence:
            extra=[]
            if label=='previous':extra=['--source',str(previous)]
            if label=='back':extra=['--release',info['upgrade']['archived']]
            proc=subprocess.run([*guest,'/usr/bin/python3','-B',tool,action,*extra],env=env,cwd=td,
                                capture_output=True,timeout=55)
            (dest/(label+'.json')).write_bytes(proc.stdout)
            if proc.stderr:(dest/(label+'.log')).write_bytes(proc.stderr)
            if proc.returncode:
                raise RuntimeError(label+': '+proc.stderr.decode(errors='replace')[-400:])
            info[label]=json.loads(proc.stdout)
            if action not in ('doctor','remove'):
                assert (folder/NEW/'checksums.json').is_file() and entry.is_file()
            else:
                assert not (folder/NEW).exists() and not entry.exists()
            assert all(p.read_bytes()==value for p,value in markers.items())
            if args.prior and entry.exists():
                snapshots[label]=entry.read_bytes()
                if label in ('previous','back'):
                    assert b'Name=Desktop Widgets Next\n' in snapshots[label]
                    assert info[label]['current']['sha256']==expected
                else:
                    assert all(f'Name{lang}=Iseul\n'.encode() in snapshots[label] for lang in ['','[ko]','[ja]'])
                    icon=Path(next(line[5:] for line in entry.read_text().splitlines() if line.startswith('Icon=')))
                    assert icon.is_relative_to(folder/NEW)
                    assert hashlib.sha256(icon.read_bytes()).hexdigest()=='d51909014f18b1b5a6fd879c324c77b44839bb5e2d31a5159689b712897f52ae'
        if args.prior:
            assert snapshots['previous']==snapshots['back']
            assert snapshots['install']==snapshots['upgrade']==snapshots['repeat']
            assert info['previous']['current']['version']==info['upgrade']['current']['version']==1
            assert info['install']['current']==info['upgrade']['current']==info['repeat']['current']
            assert expected!=info['upgrade']['current']['sha256']
        assert info['doctor']['ready']
        assert info['second']['action']==info['same']['action']=='unchanged'
        assert info['install']['current']==info['rollback']['current']==info['status']['current']
        assert info['recovery']['action']=='ready'
        print(args.name,info['install']['current']['sha256'][:12],len(info),'operations',
              *[r['check'] for r in info['doctor']['checks'] if r['status']!='OK'])
        (dest/'run.json').write_text(json.dumps({"passed":True,"checks":list(info)}))
if __name__=='__main__':main()
