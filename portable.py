#!/usr/bin/python3
"""Install a native system monitor without touching a running desktop or its settings."""
import argparse
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import sys
import tempfile
from manage import APP, DEFAULT, EXT, guard, syncdir, verify, sha, exclusive_lock

LOCATIONS = {
    "plasma": Path("plasma/plasmoids") / APP,
    "cinnamon": Path("cinnamon/desklets") / EXT,
    "xfce": Path("desktop-widgets-next-adapters/xfce/monitor"),
}

def engine_path(which):
    return Path("contents/bin/dw-engine" if which == "plasma" else "dw-engine")

def check(root, which):
    guard(root.is_dir() and not root.is_symlink(), "Missing monitor package")
    index = root / ".dwn-install.json"
    guard(index.is_file() and not index.is_symlink() and index.stat().st_size < 32768,
          "This folder does not belong to the adapter installer")
    record = json.loads(index.read_bytes())
    guard(record.get("target") == which and record.get("release") == root.name,
          "Unmanaged release")
    files = record["manifest"]
    actual = {}
    for p in root.rglob("*"):
        guard(not p.is_symlink(), "Unexpected symbolic link")
        if p.is_dir() or p == index: continue
        guard(p.is_file(), "Unexpected non-file")
        actual[str(p.relative_to(root))] = sha(p)
    guard(actual == files and str(engine_path(which)) in actual and os.access(root/engine_path(which), os.X_OK),
          "Modified monitor files. Keep them in place.")
    return root.name

def owned(data, relative, create=False):
    target = data
    for part in relative.parts:
        target /= part
        guard(not target.is_symlink(), "Unsafe deployment directory")
        if not create and not target.exists(): break
        if create: target.mkdir(exist_ok=True)
        guard(target.is_dir() and target.stat().st_uid == os.getuid(), "Unowned deployment directory")
    return target

def deploy(data, which, action, source=DEFAULT, release=None):
    guard(data.is_absolute() and not any(ord(c)<32 for c in str(data)), "Invalid data path")
    location=LOCATIONS[which]
    target=data/location
    versions=Path("desktop-widgets-next-adapters")/which/"versions"
    store=data/versions
    owned(data,location.parent)
    owned(data,versions)
    current=None
    if target.is_symlink():
        old=Path(os.readlink(target))
        guard(old.parent==store and re.fullmatch(r"[a-f0-9]{64}",old.name),
              "Keep unrelated symlinks in place.")
        current=check(old,which)
    else:
        guard(not target.exists(), "Unmanaged monitor folder already exists")
    if action=="status":
        return {"installed":current,"location":str(target),
                "versions":sorted(p.name for p in store.glob("*") if p.is_dir() and not p.is_symlink() and re.fullmatch("[0-9a-f]{64}",p.name))}
    data.mkdir(parents=True,exist_ok=True)
    owned(data,location.parent,True)
    owned(data,versions,True)
    with exclusive_lock(store/".lock"):
        guard((target.is_symlink() and current and Path(os.readlink(target))==store/current)
              or (not current and not os.path.lexists(target)), "Concurrent deployment")
        if action=="remove":
            if current:
                target.unlink()  # Only our link. All versions remain recoverable.
                syncdir(target.parent)
            return {"removed":current,"activation":"unchanged"}
        if action=="rollback":
            guard(release and re.fullmatch("[0-9a-f]{64}",release), "Specify --release from status")
            check(store/release,which)
        else:
            release=verify(source)["sha256"]
            if action=="install":guard(not current or current==release,"Use update")
            if action=="update":guard(current,"Not installed")
            dest=store/release
            if not dest.exists():
                with tempfile.TemporaryDirectory(dir=store) as stage:
                    package=Path(stage)/release
                    shutil.copytree(source/"adapters"/which,package,symlinks=True)
                    exe=package/engine_path(which)
                    exe.parent.mkdir(exist_ok=True,parents=True)
                    for name in ("LICENSE","THIRD_PARTY_NOTICES.md"):
                        shutil.copy2(source/name,package/name)
                    shutil.copy2(source/"dw-engine",exe)
                    manifest={str(p.relative_to(package)):sha(p) for p in package.rglob("*") if p.is_file()}
                    (package/".dwn-install.json").write_text(json.dumps(
                        dict(target=which,release=release,manifest=manifest)))
                    guard(verify(source)["sha256"]==release,"Source changed")
                    check(package,which)
                    package.rename(dest)
                    syncdir(store)
            check(dest,which)
        from doctor import native_checks
        checks=native_checks([("dw-engine",store/release/engine_path(which))])
        errors=[c["check"]+" "+c["value"] for c in checks if c["status"]=="FAIL"]
        guard(not errors,"Cannot run the monitor. "+" / ".join(errors))
        if current != release:
            with tempfile.TemporaryDirectory(dir=store) as stage:
                link=Path(stage)/"active"
                link.symlink_to(store/release,target_is_directory=True)
                link.replace(target)
                syncdir(target.parent)
    result={"installed":release,"previous":current,"location":str(target),"activation":"unchanged"}
    if which=="xfce":
        result["command"]=shlex.join([str(target/engine_path(which)),"--genmon"])
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("target",choices=tuple(LOCATIONS))
    p.add_argument("action",choices=["status","install","update","remove","rollback"])
    p.add_argument("--release")
    p.add_argument("--source",type=Path,default=DEFAULT)
    a=p.parse_args()
    try:
        data=Path(os.getenv("XDG_DATA_HOME") or Path.home()/".local/share")
        print(json.dumps(deploy(data,a.target,a.action,a.source,a.release),ensure_ascii=False,indent=2))
    except (ValueError,RuntimeError,TypeError,OSError,KeyError) as error:
        sys.exit(str(error))
