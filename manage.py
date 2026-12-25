#!/usr/bin/python3
"""User-only installation. Never enable, disable, or replace the original extension."""
import argparse
import contextlib
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import stat
import sys
import tempfile
import uuid

sys.dont_write_bytecode=True
APP="io.github.desktopwidgets.Next"
EXT="desktop-widgets-next@local"
ROOT=Path(__file__).resolve().parent
DEFAULT=ROOT/"build"/EXT
RELEASE=re.compile(r"\d{8}T\d{12}-[a-f0-9]{12}")
HASH=re.compile(r"[0-9a-f]{64}")


def guard(value,message):
    if not value: raise ValueError(message)


def sha(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda:f.read(65536),b""): h.update(chunk)
    return h.hexdigest()


def verify(folder):
    guard(folder.is_dir() and not folder.is_symlink(),"Missing or unsafe Iseul build: "+str(folder))
    index=folder/"checksums.json"
    guard(index.is_file() and not index.is_symlink() and index.stat().st_size<1024*1024,
          "Unmanaged files found. Keep them in place.")
    files=json.loads(index.read_bytes())
    guard(isinstance(files,dict) and {"extension.js","metadata.json","dw-engine","dw-tasks","dw-tasks-LICENSES.txt","studio/main.py",
          "studio/optics.so","schemas/gschemas.compiled"}<=files.keys(),"Incomplete build")
    actual=set()
    for path in folder.rglob("*"):
        rel=str(path.relative_to(folder))
        guard(not path.is_symlink(),"Unexpected symbolic link: "+rel)
        if path.is_dir(): continue
        guard(path.is_file(),"Unexpected node: "+rel)
        if path==index: continue
        guard(rel in files and files[rel]==sha(path),"Added or modified file: "+rel)
        guard(not path.stat().st_mode & (stat.S_ISUID|stat.S_ISGID),"Unsafe executable type")
        actual.add(rel)
    guard(actual==files.keys(),"Missing files: "+str(sorted(files.keys()-actual)))
    for name in ("dw-engine","dw-media","dw-tasks"):
        if name in files: guard(os.access(folder/name,os.X_OK),"Missing executable permission: "+name)
    meta=json.loads((folder/"metadata.json").read_bytes())
    guard(meta["uuid"]==EXT and type(meta["version"]) is int,"Unexpected extension identity")
    icon="resources/iseul.png" if meta.get("name")=="Iseul" else "resources/icon.svg"
    guard(icon in files,"Missing application icon")
    return {"sha256":sha(index),"version":meta["version"],"files":len(actual),
            "gnome":meta["shell-version"],"nativeMovies":"dw-media" in files}


def guard_idle(*, check_extension=True):
    from gi.repository import Gio, GLib
    source=Gio.SettingsSchemaSource.get_default()
    schema=source.lookup("org.gnome.shell",True) if source else None
    if schema and check_extension:
        shell=Gio.Settings.new_full(schema,None,None)
        guard(EXT not in shell.get_strv("enabled-extensions"),"Disable only Iseul (Desktop Widgets Next) before switching its files.")
    if os.getenv("DBUS_SESSION_BUS_ADDRESS"):
        bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
        for app in (APP,APP+".Terminal"):
            taken=bus.call_sync("org.freedesktop.DBus","/org/freedesktop/DBus","org.freedesktop.DBus",
                "NameHasOwner",GLib.Variant("(s)",(app,)),None,0,1800,None).unpack()[0]
            guard(not taken,"Close "+app+" before changing its files.")


def launcher(path,*,legacy=None):
    # The stable desktop file id preserves pinned icons. Reconstruct the
    # exact prior launcher for an authenticated update or rollback.
    if legacy is None:legacy=not (path/"resources/iseul.png").is_file()
    # Exec has a second level of escaping for double-quoted arguments.
    def quote(arg):
        text=str(arg).replace("%","%%")
        text=re.sub(r'(["$\x60\\])',lambda m:"\\"+m[0],text).replace("\\","\\\\")
        return '"'+text+'"'
    icon=str(path/("resources/icon.svg" if legacy else "resources/iseul.png")).replace("\\","\\\\")
    names=("Desktop Widgets Next","데스크톱 위젯 Next","デスクトップウィジェット Next") if legacy else ("Iseul",)*3
    search="" if legacy else "Desktop Widgets Next;Aurora;Firefox;"
    search_ko="" if legacy else "이슬;데스크톱 위젯;파이어폭스;Firefox;Aurora;"
    return f"""[Desktop Entry]
Type=Application
Name={names[0]}
Name[ko]={names[1]}
Name[ja]={names[2]}
Comment=Arrange widgets and customize the desktop
Comment[ko]=위젯을 배치하고 데스크톱을 꾸밉니다
Exec=/usr/bin/python3 -B {quote(path/'studio/main.py')}
TryExec=/usr/bin/python3
Icon={icon}
Categories=Settings;DesktopSettings;
Keywords=Wallpaper;Widgets;Dock;Clock;Glass;{search}
Keywords[ko]=배경화면;위젯;독;달력;유리;날씨;상단바;{search_ko}
Terminal=false
StartupNotify=true
StartupWMClass={APP}
X-DWN-Managed={EXT}
""".encode()


def syncdir(path):
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY)
    try: os.fsync(fd)
    finally: os.close(fd)


def atomic(path,data,mode=0o600):
    guard(not path.is_symlink(),"Refusing to replace symbolic link")
    fd,tmp=tempfile.mkstemp(dir=path.parent,prefix=".dwn-")
    try:
        with os.fdopen(fd,"wb") as fp:
            os.fchmod(fp.fileno(),mode)
            fp.write(data)
            fp.flush()
            os.fsync(fp.fileno())
        os.replace(tmp,path)
        syncdir(path.parent)
    finally:
        Path(tmp).unlink(missing_ok=True)


@contextlib.contextmanager
def exclusive_lock(path):
    # Open without following links or waiting on a FIFO. Reject shared-files,
    # devices and redirected locks before associating a transaction with it.
    try:
        fd=os.open(path,os.O_RDWR|os.O_CREAT|os.O_NOFOLLOW|os.O_NONBLOCK,0o600)
    except OSError as e:
        raise ValueError("Cannot open deployment lock") from e
    try:
        info=os.fstat(fd)
        guard(stat.S_ISREG(info.st_mode) and info.st_uid==os.getuid() and info.st_nlink==1,
              "Invalid deployment lock")
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        guard(os.path.samestat(info,path.lstat()),"Deployment lock changed")
        yield
    finally:
        os.close(fd)


class Deployer:
    def __init__(self,data):
        self.data=Path(data)
        guard(self.data.is_absolute() and not any(ord(c)<32 for c in str(self.data)),"Invalid XDG data path")
        self.target=self.data/"gnome-shell/extensions"/EXT
        self.entry=self.data/"applications"/(APP+".desktop")
        self.repo=self.data/"desktop-widgets-next-deploy"
        self.releases=self.repo/"releases"
        self.journal=self.repo/"transaction.json"

    @contextlib.contextmanager
    def locked(self):
        self.data.mkdir(parents=True,exist_ok=True)
        for folder in (self.target.parent.parent,self.target.parent,self.entry.parent,self.repo,self.releases):
            guard(not folder.is_symlink(),"Deployment parent must be a local directory: "+str(folder))
            folder.mkdir(mode=0o700 if folder in (self.repo,self.releases) else 0o755,exist_ok=True)
            guard(folder.stat().st_uid==os.getuid(),"Not an owned user directory: "+str(folder))
        guard(self.releases.stat().st_dev==self.target.parent.stat().st_dev,"Install and archive need one filesystem")
        with exclusive_lock(self.repo/"lock"):
            yield

    def current(self):
        guard(not self.target.is_symlink(),"Refusing symbolic link as extension")
        return verify(self.target) if self.target.exists() else None

    def check_entry(self):
        guard(not self.entry.is_symlink() and (not self.entry.exists() or
            (self.entry.is_file() and self.entry.stat().st_size<8192 and
             self.entry.read_bytes() in (launcher(self.target,legacy=True),launcher(self.target,legacy=False)))),
             "Launcher is not owned or was edited")

    def reconcile(self):
        self.check_entry()
        if self.target.exists():
            wanted=launcher(self.target)
            if not self.entry.exists() or self.entry.read_bytes()!=wanted: atomic(self.entry,wanted,0o644)
        else:
            self.entry.unlink(missing_ok=True)
            syncdir(self.entry.parent)

    def releases_list(self):
        if not self.releases.is_dir(): return []
        return sorted((p.name for p in self.releases.iterdir() if RELEASE.fullmatch(p.name)),reverse=True)

    def recover(self):
        guard(not self.journal.is_symlink(),"Invalid installation journal")
        if not self.journal.exists():
            self.current()
            self.reconcile()
            return {"action":"ready"}
        info=self.journal.lstat()
        guard(stat.S_ISREG(info.st_mode) and info.st_size<=4096 and info.st_uid==os.getuid()
              and info.st_nlink==1,"Invalid installation journal")
        tx=json.loads(self.journal.read_bytes())
        guard(isinstance(tx,dict) and set(tx)=={"before","after","archive"} and
              isinstance(tx["archive"],str) and RELEASE.fullmatch(tx["archive"]) and
              tx["before"]!=tx["after"] and all(v is None or (isinstance(v,str) and HASH.fullmatch(v))
              for v in (tx["before"],tx["after"])),"Invalid deployment journal")
        previous=self.releases/tx["archive"]
        current=self.current()
        identity=current and current["sha256"]
        if identity==tx["after"]:
            # Even a completed removal must leave a usable rollback copy.
            if tx["before"]:
                guard(verify(previous)["sha256"]==tx["before"],"Previous release has changed")
            status="completed"
        elif identity==tx["before"]: status="unchanged"
        elif current is None and tx["before"]:
            guard(verify(previous)["sha256"]==tx["before"],"Previous release has changed")
            previous.rename(self.target)
            syncdir(self.target.parent)
            syncdir(self.releases)
            status="recovered"
        else: raise RuntimeError("State changed outside installer. No files were removed.")
        self.reconcile()
        self.journal.unlink()
        syncdir(self.repo)
        return {"action":status,"current":self.current()}

    def switch(self,action,source=DEFAULT,release=None,*,pause=None):
        guard(action in ("install","update","rollback","remove","recover"),"Unknown action")
        with self.locked(), contextlib.ExitStack() as stack:
            def before_swap(current):
                if pause:
                    stack.enter_context(pause(current))
                    guard_idle()

            guard_idle(check_extension=pause is None)
            self.check_entry()
            if action=="recover":
                before_swap(self.current())
                return self.recover()
            guard(not self.journal.exists() and not self.journal.is_symlink(),"Run recover first.")
            current=self.current()
            if action=="rollback":
                names=self.releases_list()
                name=release or next((k for k in names if not current or
                    verify(self.releases/k)["sha256"]!=current["sha256"]),None)
                guard(name and RELEASE.fullmatch(name) and name in names,"No matching archived release")
                source=self.releases/name
            if action=="update": guard(current,"Iseul is not yet installed")
            wanted=None if action=="remove" else verify(source)
            if current==wanted:
                self.reconcile()
                return {"action":"unchanged","current":current}
            if action=="install": guard(not current,"Use update for an existing installation")
            if wanted:
                from doctor import preflight
                preflight(source,wanted)
            archive=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%f-")+uuid.uuid4().hex[:12]
            tx={"before":current and current["sha256"],"after":wanted and wanted["sha256"],"archive":archive}
            with tempfile.TemporaryDirectory(prefix=".staging-",dir=self.repo) as temp:
                stage=Path(temp)/EXT
                if wanted:
                    shutil.copytree(source,stage,symlinks=True)
                    guard(verify(stage)==wanted,"Build changed during installation")
                guard(self.current()==current,"Installed files changed during preflight")
                self.check_entry()
                before_swap(current)
                atomic(self.journal,json.dumps(tx).encode())
                try:
                    if current:
                        self.target.rename(self.releases/archive)
                        syncdir(self.releases)
                    if wanted: stage.rename(self.target)
                    syncdir(self.target.parent)
                    self.reconcile()
                    guard(self.current()==wanted,"Deployment integrity error")
                except BaseException:
                    self.recover()
                    raise
                self.journal.unlink()
                syncdir(self.repo)
            return {"action":action,"current":wanted,"archived":archive if current else None,
                    "profile":"preserved","activation":"unchanged"}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("action",choices=["doctor","run","verify","status","install","update","history","rollback","remove","recover"])
    p.add_argument("--source",type=Path,default=DEFAULT)
    p.add_argument("--release",help="Archived identifier to recover")
    p.add_argument("--page",default="home",help="Studio page to open when using run")
    args=p.parse_args()
    manager=Deployer(os.environ.get("XDG_DATA_HOME") or Path.home()/".local/share")
    if args.action=="verify": result=verify(args.source)
    elif args.action=="doctor":
        from doctor import diagnose
        result=diagnose(args.source,verify(args.source))
    elif args.action=="run":
        guard(os.geteuid()!=0,"Open Studio as your desktop user.")
        from doctor import PYTHON,preflight
        preflight(args.source,verify(args.source))
        os.execv(PYTHON,[PYTHON,"-B",str(args.source.resolve()/"studio/main.py"),"--page="+args.page])
    elif args.action=="history": result=manager.releases_list()
    elif args.action=="status":
        result={"current":manager.current(),"journal":manager.journal.is_file(),
                "launcher":manager.entry.is_file(),"path":str(manager.target)}
    else:
        guard(os.geteuid()!=0,"Do not use sudo. Install under the desktop user's account.")
        result=manager.switch(args.action,args.source,args.release)
    print(json.dumps(result,ensure_ascii=False,indent=2))
    if args.action=="doctor" and not result["ready"]: sys.exit(2)


if __name__=="__main__":
    try: main()
    except Exception as e:
        print("Iseul:",e,file=sys.stderr)
        sys.exit(1)
