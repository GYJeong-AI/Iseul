#!/usr/bin/python3
"""Opt-in terminal profiles. All file I/O, dconf syncs and recovery run off the compositor."""
import fcntl
import json
import os
from pathlib import Path
import re
import select
import signal
import sys
import time
sys.dont_write_bytecode=True

from gi.repository import Gio,GLib
from material import NAME,Material,colors
try:
    import gi
    gi.require_version("GLibUnix","2.0")
    from gi.repository import GLibUnix
    fd_watch=GLibUnix.fd_add_full
    signal_watch=GLibUnix.signal_add
except (ImportError,AttributeError,ValueError):
    fd_watch=GLib.unix_fd_add_full
    signal_watch=GLib.unix_signal_add

ROOT=Path(__file__).resolve().parents[2]
OBSERVED=("terminal-style","terminal-transparency","terminal-header-transparency")
GATES=("theme-enabled","terminal-theme-enabled","terminal-integration")
UUID=re.compile(r"[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}|[0-9a-f]{32}",re.I)


def settings():
    source=Gio.SettingsSchemaSource.new_from_directory(str(ROOT/"schemas"),Gio.SettingsSchemaSource.get_default(),False)
    return Gio.Settings.new_full(source.lookup("org.gnome.shell.extensions.desktop-widgets-next",False),None,None)


def optional(name,keys=()):
    schema=Gio.SettingsSchemaSource.get_default().lookup(name,True)
    return schema if schema and all(schema.has_key(k) for k in keys) else None


def store(schema,path=None):
    return Gio.Settings.new_full(schema,None,path) if schema else None


def user(obj,key):
    value=obj.get_user_value(key)
    return value.print_(True) if value is not None else None


def allowed(obj,key,variant):
    return obj.props.settings_schema.get_key(key).range_check(variant)


def change_set(obj,requested,record):
    before={}
    writes={}
    if obj is None: return before,writes
    for key,value in requested.items():
        if not obj.props.settings_schema.has_key(key): continue
        original=user(obj,key)
        previous=record.get(key)
        now=obj.get_value(key)
        target=GLib.Variant(now.get_type_string(),value)
        if not obj.is_writable(key) or not allowed(obj,key,target):
            if previous: before[key]=previous
            continue
        if previous and now.print_(True)==previous["applied"]:
            original=previous["original"]
        before[key]={"original":original,"applied":target.print_(True)}
        if not target.equal(now): writes[key]=target
    return before,writes


def batch(obj,writes):
    if not writes: return
    # Delay mode sticks to a Gio.Settings instance. Never use the instance
    # we watch for profile selection or the backup journal for delayed writes.
    target=store(obj.props.settings_schema,obj.props.path)
    target.delay()
    for key,value in writes.items():
        if value is None: target.reset(key)
        elif not target.set_value(key,value):
            target.revert()
            raise ValueError("Cannot update "+key)
    target.apply()


def revert(obj,keys,record):
    if not record: return
    if obj is None: raise ValueError("Install the matching terminal schemas to restore")
    writes={}
    for key,entry in record.items():
        if key not in keys or not obj.props.settings_schema.has_key(key):
            raise ValueError("Unexpected or unavailable terminal setting")
        now=obj.get_value(key)
        if now.print_(True)!=entry["applied"]: continue
        if not obj.is_writable(key): raise ValueError("Read-only terminal setting")
        saved=entry["original"]
        if saved is not None:
            saved=GLib.Variant.parse(now.get_type(),saved,None,None)
            if not allowed(obj,key,saved): raise ValueError("Invalid saved terminal value")
        writes[key]=saved
    batch(obj,writes)


class Profiles:
    def __init__(self,source,ptyxis):
        self.source=source
        self.material=Material() if ptyxis else None
        if ptyxis:
            self.key="ptyxis-theme-backup"
            self.selection=("default-profile-uuid","profile-uuids")
            self.style="interface-style"
            self.keys=("palette","opacity")
            self.path="/org/gnome/Ptyxis/Profiles/{}/"
            self.list=self.app=store(optional("org.gnome.Ptyxis",(*self.selection,self.style)))
            self.schema=optional("org.gnome.Ptyxis.Profile",self.keys)
        else:
            self.key="terminal-theme-backup"
            self.selection=("default","list")
            self.style="theme-variant"
            self.keys=("use-theme-colors","foreground-color","background-color","use-transparent-background",
                       "use-theme-transparency","background-transparency-percent")
            self.path="/org/gnome/terminal/legacy/profiles:/:{}/"
            self.list=store(optional("org.gnome.Terminal.ProfilesList",self.selection))
            self.app=store(optional("org.gnome.Terminal.Legacy.Settings",(self.style,)))
            self.schema=optional("org.gnome.Terminal.Legacy.Profile",self.keys[:3])

    def profile(self,ident):
        if not isinstance(ident,str) or not UUID.fullmatch(ident): raise ValueError("Invalid terminal profile identifier")
        return store(self.schema,self.path.format(ident))

    def save(self,record):
        encoded=json.dumps(record,separators=(",",":"),sort_keys=True)
        if self.source.get_string(self.key)!=encoded:
            if not self.source.set_string(self.key,encoded): raise ValueError("Cannot journal terminal settings")
            Gio.Settings.sync()

    def restore(self,data):
        if not data: return
        if "id" not in data: raise ValueError("Invalid terminal recovery record")
        revert(self.profile(data["id"]),self.keys,data["profile"])
        revert(self.app,[self.style],data["application"])
        Gio.Settings.sync()
        if self.material: self.material.remove(data["files"])
        self.save({})

    def sync(self,active):
        data=json.loads(self.source.get_string(self.key))
        if type(data) is not dict: raise ValueError("Invalid terminal recovery record")
        if not active or not self.schema or not self.list:
            self.restore(data)
            return
        ident=self.list.get_string(self.selection[0])
        if not UUID.fullmatch(ident) or ident not in self.list.get_strv(self.selection[1]):
            self.restore(data)
            return
        if data and data.get("id")!=ident:
            self.restore(data)
            data={}
        liquid=self.source.get_string("terminal-style")=="liquid"
        transparency=self.source.get_int("terminal-transparency")
        profile=self.profile(ident)
        files={}
        actions=[]
        if self.material:
            alpha=1-self.source.get_int("terminal-header-transparency")/100
            files,actions=self.material.plan(data.get("files",{}),liquid,alpha)
            desired={"palette":NAME,"opacity":1-transparency/100}
        else:
            background,foreground=colors(liquid)
            desired=dict(zip(self.keys,(False,foreground,background,True,False,transparency)))
        native,writes=change_set(profile,desired,data.get("profile",{}))
        app,style=change_set(self.app,{self.style:"dark"},data.get("application",{}))
        record={"id":ident,"profile":native,"application":app,"files":files}
        # Originals and current/intended hashes are durable before any change.
        self.save(record)
        for asset,content in actions: asset.put(content)
        batch(profile,writes)
        batch(self.app,style)
        Gio.Settings.sync()
        if self.material:
            files.pop("pending",None)
            for key,hashes in files["hashes"].items(): files["hashes"][key]=hashes[:1]
            self.save(record)


class Worker:
    def __init__(self):
        self.source=settings()
        self.managers=[Profiles(self.source,i) for i in (False,True)]
        self.pending=0
        self.loop=GLib.MainLoop()

    def apply(self,active):
        self.pending=0
        enabled=active and all(self.source.get_boolean(k) for k in GATES)
        success=True
        for manager in self.managers:
            try: manager.sync(enabled)
            except Exception as error:
                success=False
                print(f"{manager.key} · {error}",file=sys.stderr,flush=True)
        if active:
            print("ready" if success else "conflict",flush=True)
        return success

    def changed(self,*_args):
        if not self.pending:
            def update():
                self.apply(True)
                return GLib.SOURCE_REMOVE
            self.pending=GLib.timeout_add(80,update)

    def stop(self,*_args):
        self.loop.quit()
        return GLib.SOURCE_REMOVE

    def run(self):
        # A private pipe ties lifetime to the enabling extension, including
        # loss of the parent process. A rapid reopen waits on the same lock.
        if select.select([0],[],[],0)[0]: return True
        for key in (*OBSERVED,*GATES): self.source.connect("changed::"+key,self.changed)
        for obj in self.managers:
            if obj.list:
                for key in obj.selection: obj.list.connect("changed::"+key,self.changed)
        fd_watch(GLib.PRIORITY_DEFAULT,0,GLib.IO_IN|GLib.IO_ERR|GLib.IO_HUP,self.stop)
        signal_watch(GLib.PRIORITY_DEFAULT,signal.SIGTERM,self.stop)
        try:
            self.apply(True)
            self.loop.run()
        finally:
            success=self.apply(False)
        return success


def run(command):
    folder=Path(GLib.get_user_runtime_dir())/"dw-next"
    folder.mkdir(parents=True,mode=0o700,exist_ok=True)
    if folder.is_symlink() or folder.stat().st_uid!=os.getuid(): raise ValueError("Untrusted runtime directory")
    fd=os.open(folder/"terminal.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        deadline=time.monotonic()+4
        while True:
            try:
                fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if command=="restore" or time.monotonic()>deadline: raise ValueError("Turn off Iseul first")
                time.sleep(.04)
        worker=Worker()
        return worker.run() if command=="watch" else worker.apply(False)
    finally: os.close(fd)


if __name__=="__main__":
    if sys.argv[1:] not in (["watch"],["restore"]): raise SystemExit("Use watch or restore")
    try: raise SystemExit(0 if run(sys.argv[1]) else 1)
    except (ValueError,OSError,GLib.Error) as e: raise SystemExit(str(e))
