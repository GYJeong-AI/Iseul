#!/usr/bin/python3
"""Read/write actual GJS wallpaper history using only local disposable data."""
from pathlib import Path
import argparse,contextlib,fcntl,json,os,subprocess,tempfile
ROOT=Path(__file__).resolve().parents[1]
ITEM={"uri":"file:///demo/old.png","kind":"image","lastUsed":"2026-09-07T00:00:00Z"}
NEXT=dict(uri="file:///demo/new.webm",kind="live")
OLD=dict(uri=ITEM["uri"],kind="image")
@contextlib.contextmanager
def temp(folder):
    with tempfile.TemporaryDirectory(prefix="dwn-recents-") as d:
        base=Path(d)
        private=base/"data/desktop-widgets-next"
        private.mkdir(parents=True,mode=0o700)
        runtime=base/"run"
        runtime.mkdir(mode=0o700)
        env=dict(PATH='/usr/bin:/bin',LANG='C.UTF-8',GSETTINGS_BACKEND='memory',HOME=d,
            DWN_LIBRARY_LAB=d,XDG_DATA_HOME=str(base/"data"),XDG_RUNTIME_DIR=str(runtime))
        def add(*items):
            p=subprocess.run(['gjs','-m',ROOT/'tests/library_driver.js',folder,json.dumps(items or [NEXT])],
                env=env,check=True,capture_output=True,timeout=9)
            return json.loads(p.stdout)["errors"]
        yield private/"library.json",add,base

def cases(folder,old):
    def sample(items):
        return json.dumps(dict(version=1,items=items,extra=2**70+99)).encode()
    for tag,raw in (("malformed-row",sample([ITEM,{"kind":"live"}])),("unknown-version",b'{"version":3,"items":[]}'),
                    ("wrong-kind",sample([dict(ITEM,kind="document")])),("bad-json",b'{"version":1'),
                    ("too-large",sample([ITEM])+b' '*131072),("invalid-utf8",sample([ITEM]).replace(b"old",b"\xff")),
                    ("remote",sample([dict(ITEM,uri="https://example.invalid/photo.png")])),
                    ("duplicate",sample([ITEM,ITEM]))):
        with temp(folder) as (path,write,base):
            path.write_bytes(raw)
            errors=write()
            yield tag,bool(errors) and path.read_bytes()==raw
    with temp(folder) as (path,write,base):
        raw=sample([dict(ITEM,editor=dict(rating=2**87+15))])
        path.write_bytes(raw)
        errors=write(NEXT,OLD)
        data=json.loads(path.read_bytes())
        yield "unknown-fields",not errors and data.get("extra")==2**70+99 and data["items"][0].get("editor")==dict(rating=2**87+15)
    for tag in ("symlink","hardlink","redirect-folder"):
        with temp(folder) as (path,write,base):
            other=base/'demo'
            other.mkdir()
            target=other/'library.json'
            raw=sample([ITEM])
            target.write_bytes(raw)
            if tag=='symlink':path.symlink_to(target)
            elif tag=='hardlink':os.link(target,path)
            else:
                path.parent.rmdir()
                path.parent.symlink_to(other)
            errors=write()
            yield tag,bool(errors) and target.read_bytes()==raw and path.read_bytes()==raw
    with temp(folder) as (path,write,base):
        ok=not write(NEXT,OLD,NEXT)
        data=json.loads(path.read_bytes())
        yield "mru",ok and path.stat().st_mode&0o777==0o600 and [r.get("uri") for r in data["items"]]==[NEXT["uri"],OLD["uri"]]
    if old:return
    with temp(folder) as (path,write,base):
        raw=sample([ITEM])
        path.write_bytes(raw)
        start=path.stat()
        yield "resume-no-rewrite",not write(OLD,OLD,OLD) and path.stat().st_ino==start.st_ino and path.read_bytes()==raw
    with temp(folder) as (path,write,base):
        raw=b'{"version":1,"items":[],"items":[]}'
        path.write_bytes(raw)
        yield "duplicate-fields",bool(write()) and path.read_bytes()==raw
    with temp(folder) as (path,write,base):
        os.mkfifo(path)
        yield "fifo",bool(write()) and path.is_fifo()
    with temp(folder) as (path,write,base):
        raw=sample([ITEM])
        path.write_bytes(raw)
        target=base/'other'
        target.write_bytes(b'keep')
        path.with_name('.dwn-library.previous').symlink_to(target)
        yield "backup-link",bool(write()) and path.read_bytes()==raw and target.read_bytes()==b'keep'
    with temp(folder) as (path,write,base):
        raw=sample([ITEM])
        path.write_bytes(raw)
        lock=base/"run/dw-next/profile.lock"
        lock.parent.mkdir(mode=0o700)
        with lock.open('w') as fd:
            fcntl.flock(fd,fcntl.LOCK_EX)
            yield "writer-lock",bool(write()) and path.read_bytes()==raw
        yield "backup",not write() and path.with_name('.dwn-library.previous').read_bytes()==raw
    with temp(folder) as (path,write,base):
        raw=sample([dict(ITEM,uri=f"file:///demo/{i:03}.jpg") for i in range(128)])
        path.write_bytes(raw)
        ok=not write(NEXT)
        items=json.loads(path.read_bytes())["items"]
        yield "bounded",ok and len(items)==128 and items[0]["uri"]==NEXT["uri"] and items[-1]["uri"].endswith("126.jpg")

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument('--baseline',action='store_true')
    p.add_argument('--variant')
    args=p.parse_args()
    build=ROOT/"build"/("variants/"+args.variant if args.variant else "desktop-widgets-next@local")
    report=dict(cases(build,args.baseline))
    print(json.dumps(report,indent=2))
    if not args.baseline and not all(report.values()):raise SystemExit(1)
