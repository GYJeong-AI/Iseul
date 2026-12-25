"""Settings and profile rules shared by Studio, import and diagnostics."""
from contextlib import contextmanager
import fcntl
import json
import math
import os
from pathlib import Path
import re
from urllib.parse import urlsplit,unquote

from gi.repository import Gio, GLib

ROOT=Path(__file__).resolve().parents[1]
SCHEMA="org.gnome.shell.extensions.desktop-widgets-next"
UI="io.github.desktopwidgets.Next"
UUID="desktop-widgets-next@local"
WIDGETS=("calendar","todo","storage","folders","network","weather","music")
SURFACES=WIDGETS+("topbar","dock")
MATERIAL=("glass-radius","glass-blur","glass-tint","glass-refraction","transparency")
TEXT=("title-font","title-size","body-font","body-size","text-color")
INTERNAL={"migration-id","terminal-dark-migrated","terminal-theme-backup","ptyxis-theme-backup"}
DATA=Path(GLib.get_user_data_dir())/"desktop-widgets-next"


def settings(name=SCHEMA, legacy=False):
    directory=ROOT / ("resources/v41" if legacy else "schemas")
    src=Gio.SettingsSchemaSource.new_from_directory(str(directory),Gio.SettingsSchemaSource.get_default(),False)
    schema=src.lookup(name,False)
    if not schema:
        raise ValueError(f"Missing settings schema {name}")
    return Gio.Settings.new_full(schema,None,None)


@contextmanager
def profile_lock():
    folder=Path(GLib.get_user_runtime_dir())/"dw-next"
    folder.mkdir(mode=0o700,parents=True,exist_ok=True)
    if folder.is_symlink() or folder.stat().st_uid!=os.getuid():
        raise PermissionError("Untrusted runtime directory")
    fd=os.open(folder/"profile.lock",os.O_CREAT|os.O_RDWR|os.O_NOFOLLOW,0o600)
    try:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield
    finally:
        os.close(fd)


def local_uri(value):
    u=urlsplit(value)
    if (u.scheme!="file" or u.netloc not in ("","localhost") or not u.path.startswith("/")
        or u.query or u.fragment or re.search(r"[\x00-\x1f\x7f]",unquote(value))):
        raise ValueError("Local files only")


def valid_location(obj):
    return (isinstance(obj,dict) and isinstance(obj.get("name"),str) and bool(obj["name"].strip())
        and all(type(obj.get(key)) in (int,float) and abs(obj[key])<=maximum
                for key,maximum in [("latitude",90),("longitude",180)]))


def validate(key,value):
    if isinstance(value,float) and not math.isfinite(value):
        raise ValueError(key)
    if key in ("linked-type","linked-appearance"):
        valid=WIDGETS if key=="linked-type" else SURFACES
        if not isinstance(value,(list,tuple)) or any(k not in valid for k in value) or len(value)!=len(set(value)):
            raise ValueError(key)
    if key=="network-interface" and not re.fullmatch(r"[a-zA-Z0-9_.:-]{1,15}",value):
        raise ValueError(key)
    if key.endswith("-text-color") and not re.fullmatch(r"auto|#[0-9a-fA-F]{6}",value):
        raise ValueError(key)
    if key.endswith("-font") and (not value or len(value)>256 or re.search(r'[\x00-\x1f"\\;{}]',value)):
        raise ValueError(key)
    if key in ("wallpaper-uri","wallpaper-fallback-uri") and value:
        local_uri(value)
    if key in ("positions","wallpaper-framing","weather-location","folders-locations"):
        data=json.loads(value)
        if key=="folders-locations":
            if not isinstance(data,list) or len(data)>12:
                raise ValueError(key)
            seen=set()
            for row in data:
                uri=row.get("uri") if isinstance(row,dict) else ""
                local_uri(uri or "")
                normalized=os.path.normpath(unquote(urlsplit(uri).path))
                if normalized in seen:
                    raise ValueError("Duplicate folder")
                seen.add(normalized)
            return
        if not isinstance(data,dict):
            raise ValueError(key)
        if key=="weather-location":
            if data and not valid_location(data):
                raise ValueError(key)
            return
        for name,xy in data.items():
            if not isinstance(xy,dict) or any(type(xy.get(k)) not in (float,int) or not math.isfinite(xy[k])
                                             for k in ("x","y")):
                raise ValueError(key)
            if key=="positions":
                if (not re.fullmatch("[a-z][a-z0-9-]*",name) or not isinstance(xy.get("connector"),str)
                    or type(xy.get("monitor")) is not int or xy["monitor"]<0):
                    raise ValueError(key)
            elif any(not 0<=xy[k]<=1 for k in ("x","y")):
                raise ValueError(key)


def typed(schema,key,value):
    if not schema.has_key(key): raise ValueError(key)
    spec=schema.get_key(key)
    kind=spec.get_value_type().dup_string()
    if ((kind=="i" and type(value) is not int) or
        (kind=="b" and type(value) is not bool) or
        (kind=="d" and type(value) not in (int,float)) or
        (kind=="s" and (not isinstance(value,str) or "\x00" in value or len(value)>1_048_576)) or
        (kind=="as" and (not isinstance(value,(list,tuple)) or not all(isinstance(x,str) for x in value)))):
        raise ValueError(key)
    validate(key,value)
    variant=GLib.Variant(kind,value)
    if not spec.range_check(variant):
        raise ValueError(key)
    return variant


class Conflict(Exception):
    pass


class Draft:
    """Optimistic edits with a per-key base. External clean keys stay live."""
    def __init__(self,store):
        self.store=store
        self.schema=store.props.settings_schema
        self.edits={}
        self.base={}

    def raw(self,key):
        if key in self.edits:
            return self.edits[key]
        return self.store.get_value(key).unpack()

    def get(self,key):
        group,_,suffix=key.partition("-")
        if ((group in SURFACES and suffix in MATERIAL and group in self.raw("linked-appearance"))
                or (group in WIDGETS and suffix in TEXT and group in self.raw("linked-type"))):
            return self.raw("common-"+suffix)
        return self.raw(key)

    def edit(self,key,value):
        if key in INTERNAL:
            raise ValueError(key)
        typed(self.schema,key,value)
        current=self.store.get_value(key).unpack()
        if current==value:
            self.edits.pop(key,None)
            self.base.pop(key,None)
        else:
            self.base.setdefault(key,current)
            self.edits[key]=value

    def set_linked(self,group,linked,text=False):
        which="linked-type" if text else "linked-appearance"
        shared=TEXT if text else MATERIAL
        if group not in (WIDGETS if text else SURFACES):
            raise ValueError(group)
        groups=list(self.raw(which))
        if linked and group not in groups:
            groups.append(group)
        elif not linked and group in groups:
            groups.remove(group)
            # On the first independent edit start at the current shared
            # values. A previously saved custom material remains recoverable.
            if not text and all(self.store.get_user_value(group+"-"+name) is None and
                   group+"-"+name not in self.edits for name in shared):
                for name in shared:
                    self.edit(group+"-"+name,self.get("common-"+name))
        self.edit(which,groups)

    def defaults(self,keys):
        for key in keys:
            if key not in INTERNAL:
                self.edit(key,self.schema.get_key(key).get_default_value().unpack())

    def cancel(self):
        self.base.clear()
        self.edits.clear()

    def conflicts(self):
        return [key for key in self.edits if self.store.get_value(key).unpack() not in
                (self.base[key],self.edits[key])]

    def commit(self,overwrite=False):
        with profile_lock():
            if not overwrite and self.conflicts():
                raise Conflict(", ".join(self.conflicts()))
            batch=Gio.Settings.new_full(self.schema,None,None)
            writes={key:typed(self.schema,key,val) for key,val in self.edits.items()}
            batch.delay()
            try:
                for key,value in writes.items():
                    if not batch.is_writable(key) or not batch.set_value(key,value):
                        raise PermissionError(key)
                batch.apply()
                Gio.Settings.sync()
                for key,value in writes.items():
                    if not self.store.get_value(key).equal(value):
                        raise Conflict(key)
            except BaseException:
                batch.revert()
                raise
        self.cancel()
