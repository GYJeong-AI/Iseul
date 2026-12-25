#!/usr/bin/python3
"""Package only declared inputs. Never export user files, caches, rootfs or raw test output."""
import argparse
import json
import os
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile

ROOT=Path(__file__).resolve().parents[1]
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT))
from manage import verify,sha,DEFAULT,EXT
from tools import release_inputs

PRODUCT="iseul-"+json.loads((ROOT/"package.json").read_text())["version"]
BUNDLE=PRODUCT+"-linux-"+platform.machine()
BASE=("LICENSE","THIRD_PARTY_NOTICES.md","README.md","install.py","manage.py","doctor.py","portable.py")
SOURCES=("tsconfig.json","metadata.json","extension.js","prefs.js","package.json",".gitignore")
TREES=("adapters","schemas","resources","platform","shell","studio","tools","tests")
CARGO=release_inputs.CRATES
ALLOWED={'.svg','.png','.txt','.json','.xml','.html','.md','.mjs','.js','.ts','.qml','.css',
         '.palette','.c','.h','.rs','.py','.sh','.csv','.mp4'}
EPOCH=int(os.environ.get('SOURCE_DATE_EPOCH','1797292800'))

def file(source,target):
    if source.is_symlink() or not source.is_file():raise ValueError(f'Unsafe input {source}')
    target.parent.mkdir(parents=True,exist_ok=True)
    shutil.copyfile(source,target)
    target.chmod(0o755 if source.stat().st_mode&0o111 else 0o644)

def tree(source,target):
    if source.is_symlink() or not source.is_dir():raise ValueError(source)
    for item in sorted(source.rglob('*')):
        if item.is_symlink():raise ValueError(item)
        if item.is_dir() or '__pycache__' in item.parts or item.suffix in {'.pyc','.so','.compiled'}:continue
        if item.suffix not in ALLOWED:raise ValueError(f'Unknown input {item}')
        file(item,target/item.relative_to(source))

SCREENSHOTS = (
    "desktop.png",
    "glass-date.png",
    "classic.png",
    "home.png",
    "page-calendar.png",
    "page-music.png",
    "page-topbar.png",
    "page-network.png",
    "page-dock.png",
    "glass-quick.png",
    "firefox-browser.png",
    "firefox-glass.png",
    "ptyxis.png",
    "page-terminal.png",
    "page-wallpaper.png",
    "playing.png",
    "shared.png",
    "data-page.png",
)

TRANSLATIONS=("README.ko.md","README.ja.md","README.zh-CN.md")

def docs(dest):
    for name in TRANSLATIONS:
        file(ROOT/name,dest/name)
    for lang in ("en","ko","ja","zh-CN"):
        for state in ("active","idle"):
            icon=f"docs/images/language-{lang}-{state}.svg"
            file(ROOT/icon,dest/icon)
    for name in SCREENSHOTS:
        file(ROOT/"docs/screenshots"/name,dest/"docs/screenshots"/name)
    for name in BASE:file(ROOT/name,dest/name)
    for name in ("guide.ko.md","install.md","compatibility.md","features.csv","firefox-theme.md","release.md"):
        source=ROOT/"docs"/name
        if source.exists():file(source,dest/"docs"/name)

def vendor(dest):
    if (ROOT/'vendor').is_dir() and (ROOT/'.cargo/config.toml').is_file():
        shutil.copytree(ROOT/'vendor',dest/'vendor',symlinks=True)
    else:
        subprocess.run(['cargo','vendor','--versioned-dirs','--locked','--offline',
                        '--manifest-path','planner/Cargo.toml',dest/'vendor'],
                       check=True,cwd=ROOT,stdout=subprocess.DEVNULL)
    (dest/'.cargo').mkdir()
    (dest/'.cargo/config.toml').write_text(
        '[source.crates-io]\nreplace-with = "vendored-sources"\n'
        '[source.vendored-sources]\ndirectory = "vendor"\n[net]\noffline = true\n')
    # A source release can be rebuilt using only the files in the archive.
    for package in (dest/'vendor').iterdir():
        index=json.loads((package/'.cargo-checksum.json').read_text())
        for rel,expected in index['files'].items():
            if (package/rel).resolve().parent!=package.resolve() and package.resolve() not in (package/rel).resolve().parents:
                raise ValueError(rel)
            if sha(package/rel)!=expected:raise ValueError('Vendor checksum: '+rel)

def public_tree(dest):
    docs(dest)
    for name in SOURCES:file(ROOT/name,dest/name)
    for name in TREES:tree(ROOT/name,dest/name)
    for project in CARGO:
        for name in ("Cargo.lock","Cargo.toml"):
            file(ROOT/project/name,dest/project/name)
        tree(ROOT/project/'src',dest/project/'src')
    for name in ('media/build.rs','planner/NOTICES.txt'):file(ROOT/name,dest/name)

    check_links(dest)
    check_public(dest)


def check_public(dest):
    # No generated evidence, profile files, host paths or credential material.
    # Only the application artwork and the three declared JSON inputs belong
    # to the copied subtrees. Review new data files before adding them here.
    allowed={'resources/iseul.png','resources/shore.png','adapters/cinnamon/metadata.json',
             'adapters/plasma/metadata.json','tests/prism_cases.json','package.json',
             'metadata.json','tsconfig.json'}
    allowed.update("docs/screenshots/"+name for name in SCREENSHOTS)
    suspect=re.compile(rb'/home/[^/\s]{2,32}/(?:Documents|Pictures|\.mozilla|\.codex)/|'
                       rb'/tmp/dwn-lab-[a-z0-9_]{8}/|/home/[a-zA-Z0-9._-]+/|/run/user/[0-9]+/|'
                       rb'-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----|'
                       rb'(?:gh[pousr]_|github_pat_|sk-proj-)[a-zA-Z0-9_-]{24,}')
    for path in dest.rglob('*'):
        rel=path.relative_to(dest)
        if path.is_symlink():
            raise ValueError(f'Symlink in public tree: {rel}')
        if path.is_dir():continue
        if (rel.as_posix()!='.gitignore' and any(k.startswith('.') for k in rel.parts)
                or path.suffix in ('.mp4','.png','.json') and rel.as_posix() not in allowed
                or any(ord(c)<32 for c in str(rel)) or path.stat().st_size>10*1024*1024
                or suspect.search(path.read_bytes())):
            raise ValueError(f'Review unexpected or private data before export: {rel}')


def source(dest):
    public_tree(dest)
    vendor(dest)

def bundle(dest):
    docs(dest)
    info=verify(DEFAULT)
    release_inputs.require_match(ROOT,info['sha256'],DEFAULT.parent/release_inputs.RECEIPT)
    target=dest/'build'/EXT
    shutil.copytree(DEFAULT,target,symlinks=True)
    if verify(target)!=info:raise ValueError('Changed while staging')
    (dest/'BUILD.json').write_text(json.dumps(info,sort_keys=True,indent=2)+'\n')
    return info

def report(dest):
    tree(ROOT/'docs',dest/'docs')
    for key in ("LICENSE","THIRD_PARTY_NOTICES.md","tests/firefox.js",
                "tests/measure_firefox.py","platform/core/windowGroupView.js"):
        file(ROOT/key,dest/key)

def check_links(root):
    # A valid workspace link may still be broken once the package is unpacked.
    from urllib.parse import unquote
    for path in [root/"README.md",*(root/n for n in TRANSLATIONS),*(root/"docs").rglob("*.md")]:
        if not path.is_file(): continue
        for link in re.findall(r'\]\(([^()\s]+)\)',path.read_text()):
            if link.startswith(("https://","http://","#")):continue
            target=(path.parent/unquote(link.split("#")[0])).resolve()
            if root.resolve() not in target.parents or not target.exists():
                raise ValueError(f'Broken relative link in {path.name}: {link}')

def archive(root,output):
    if not root.is_dir():raise ValueError(root)
    with tarfile.open(output,'x:xz',format=tarfile.PAX_FORMAT,preset=5,dereference=True) as tar:
        for path in [root,*sorted(root.rglob('*'))]:
            if path.is_symlink() or not (path.is_dir() or path.is_file()):raise ValueError(path)
            rel=path.relative_to(root.parent).as_posix()
            if any(ord(c)<32 for c in rel):raise ValueError(path)
            info=tar.gettarinfo(str(path),arcname=rel)
            info.uid=info.gid=0
            info.uname=info.gname=''
            info.mtime=EPOCH
            info.mode=0o755 if path.is_dir() or info.mode&0o111 else 0o644
            if path.is_file():
                with path.open('rb') as data:tar.addfile(info,data)
            else:tar.addfile(info)
    return sha(output)

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument("--name",default="release")
    ap.add_argument("--reports",action="store_true")
    ap.add_argument("--stage-only",action="store_true",help="Prepare offline sources and executable tree for tests")
    ap.add_argument("--public-tree",action="store_true",
                    help="Stage only the Git source tree without reports, binaries or vendored crates")
    args=ap.parse_args()
    if args.public_tree and (args.reports or args.stage_only):
        ap.error("--public-tree is a separate source-only export")
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]*',args.name):raise ValueError('Invalid output name')
    dist=ROOT/'dist'
    dist.mkdir(exist_ok=True)
    dest=dist/args.name
    if dest.exists() or dest.is_symlink():raise ValueError('Choose a fresh output name')
    with tempfile.TemporaryDirectory(dir=dist) as work:
        tmp=Path(work)
        archives=tmp/'artifacts'
        archives.mkdir()
        if args.public_tree:
            public_tree(archives)
            archives.rename(dest)
            print(dest)
            return
        binary=tmp/BUNDLE
        sources=tmp/(PRODUCT+'-source')
        info=bundle(binary)
        source(sources)
        release_inputs.require_match(sources,info['sha256'],DEFAULT.parent/release_inputs.RECEIPT)
        payload=[binary,sources]
        if args.reports:
            check=tmp/(PRODUCT+'-validation')
            report(check)
            payload.append(check)
        for path in payload:check_links(path)
        if args.stage_only:
            for path in payload:path.rename(archives/path.name)
        else:
            signatures=[]
            for path in payload:
                target=archives/(path.name+'.tar.xz')
                signatures.append(f'{archive(path,target)}  {target.name}\n')
            (archives/'SHA256SUMS').write_text(''.join(signatures))
        archives.rename(dest)
        print(dest,info["sha256"])
if __name__=='__main__':main()
