#!/usr/bin/python3
"""Verify a finished Iseul delivery without executing or unpacking any tar member."""
import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import sys
import tarfile

root=Path(__file__).resolve().parents[1]


def digest(file):
    with file.open('rb') as stream:return hashlib.file_digest(stream,'sha256').hexdigest()


def verify(folder,with_reports=True):
    sums=(folder/'SHA256SUMS').read_text().splitlines()
    expected={'iseul-1.0.0-'+tag for tag in ('linux-x86_64','source','validation')}
    if not with_reports:expected.remove("iseul-1.0.0-validation")
    runtime=Path('build/desktop-widgets-next@local')
    index=json.loads((root/runtime/'checksums.json').read_bytes())
    assert len(index)>0
    output={}
    common={}
    for line in sums:
        signature,name=line.split('  ')
        assert re.fullmatch('[a-f0-9]{64}',signature)
        prefix=name.removesuffix('.tar.xz')
        assert prefix in expected and name==prefix+'.tar.xz'
        expected.remove(prefix)
        archive=folder/name
        assert archive.is_file() and not archive.is_symlink() and signature==digest(archive)
        files={}
        total=0
        seen=set()
        with tarfile.open(archive,mode='r|xz') as tar:
            for m in tar:
                path=PurePosixPath(m.name)
                assert m.name==str(path) and path.parts[0]==prefix and '..' not in path.parts
                assert m.uid==m.gid==0 and m.mode in (0o644,0o755)
                assert m.name not in seen and not m.linkname
                seen.add(m.name)
                if m.isdir():continue
                assert m.isfile()
                target=path.relative_to(prefix)
                assert not {'.git','__pycache__','evidence','dist','node_modules'}&set(target.parts)
                assert target.suffix not in ('.log','.pyc','.sqlite','.db')
                file=tar.extractfile(m)
                data=file.read()
                assert len(data)==m.size
                sha=hashlib.sha256(data).hexdigest()
                if target.parts[0] not in ('.cargo','vendor') and str(target)!='BUILD.json':
                    p=root/target
                    assert p.is_file() and not p.is_symlink() and digest(p)==sha,(archive,target)
                    assert (m.mode==0o755)==bool(p.stat().st_mode&0o111)
                    if target.suffix in ('.html','.js','.ts','.py','.md','.csv','.json','.sh','.rs'):
                        assert not re.search(rb'/home/[^/\s]{2,32}/(?:Documents|Pictures|\.mozilla|\.codex)/|/run/user/\d{3,}/|/tmp/dwn-lab-[a-z0-9_]{8}/',data),target
                if target.name in ('manage.py','README.md') and len(target.parts)==1:
                    assert common.setdefault(str(target),sha)==sha
                files[str(target)]=sha
                total+=m.size
        assert 'LICENSE' in files
        if prefix.endswith('x86_64'):
            runtime_map={n.removeprefix(str(runtime)+'/'):h for n,h in files.items()
                         if n.startswith(str(runtime)+'/') and not n.endswith('/checksums.json')}
            assert runtime_map==index
            assert all(n in files for n in ('BUILD.json','manage.py','docs/install.md','docs/firefox-theme.md'))
        elif prefix.endswith('source'):
            assert all(n in files for n in ('package.json','tools/build.py','studio/optics.c','resources/iseul.png',
                         'tests/prism_package.py','tests/prism_tabmotion.py','.cargo/config.toml'))
            assert any(n.startswith('vendor/') for n in files)
        else:
            assert 'docs/prism/index.html' in files and 'docs/prism/checks/features.csv' in files
            for member in root.glob('docs/prism/**/*'):
                if member.is_file():assert member.relative_to(root).as_posix() in files
            assert all(n not in files for n in ('reference-comparison.png','before.tar','manage.py'))
        output[name]=dict(sha256=signature,files=len(files),expanded=total,packed=archive.stat().st_size)
    assert not expected
    print(json.dumps(output,indent=2))


if __name__=='__main__':
    import argparse
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("--pair",action="store_true",help="Expect just executable and offline source")
    args=parser.parse_args()
    if not __debug__:parser.error("Assertions are required for verification")
    verify(args.folder,not args.pair)
