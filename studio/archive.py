#!/usr/bin/python3
"""Versioned private snapshots. Never copy media, credentials or terminal ownership."""
import argparse
import base64
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile

sys.dont_write_bytecode=True
from gi.repository import Gio,GLib
from workspace import DATA,SCHEMA,UI,UUID,profile_lock,settings,typed
from migrate import files_from,read_item,check_data,LIMITS,PENDING

STATE=Path(GLib.get_user_state_dir())/"desktop-widgets-next"
JOURNAL=STATE/"restore.json"
MAX=18*1024*1024
SKIP={"terminal-theme-backup","ptyxis-theme-backup","terminal-integration"}
FORMAT="desktop-widgets-next/1"


def encode(obj):
    return json.dumps(obj,allow_nan=False,ensure_ascii=False,sort_keys=True,separators=(",",":")).encode()


def digest(obj):
    return hashlib.sha256(encode(obj)).hexdigest()


def snapshot():
    data={}
    for name in (SCHEMA,UI):
        node=settings(name)
        data[name]={}
        for key in node.props.settings_schema.list_keys():
            if key in SKIP: continue
            value=node.get_user_value(key)
            if value is not None: data[name][key]=value.unpack()
    assets={k:base64.b64encode(v).decode() for k,v in files_from(DATA).items()}
    return {"format":FORMAT,"settings":data,"files":assets}


def validate_payload(data):
    if (not isinstance(data,dict) or set(data)!={"format","settings","files"} or data["format"]!=FORMAT
        or not isinstance(data["settings"],dict) or set(data["settings"])!={SCHEMA,UI}
        or not isinstance(data["files"],dict) or data["files"].keys()-LIMITS.keys()):
        raise ValueError("Unsupported profile format")
    for name,changes in data["settings"].items():
        schema=settings(name).props.settings_schema
        if not isinstance(changes,dict): raise ValueError("Invalid settings")
        for key,value in changes.items():
            if key in SKIP or not schema.has_key(key):
                raise ValueError("Unknown or private setting")
            if key=="migration-id" and (not isinstance(value,str) or (value and
                (len(value)!=64 or any(ch not in '0123456789abcdef' for ch in value)))):
                raise ValueError("Invalid migration id")
            typed(schema,key,value)
    for name,text in data["files"].items():
        raw=base64.b64decode(text,validate=True)
        if len(raw)>LIMITS[name]: raise ValueError("Profile item too large")
        if base64.b64encode(raw).decode()!=text:
            raise ValueError("Noncanonical profile item")
        check_data(name,raw)


def write_private(path,raw,replace=False):
    if path.is_symlink() or (path.exists() and not path.is_file()):
        raise ValueError("Unsafe destination")
    fd,temp=tempfile.mkstemp(dir=path.parent,prefix=".dwn-profile-")
    try:
        with os.fdopen(fd,"wb") as stream:
            stream.write(raw)
            stream.flush()
            os.fsync(stream.fileno())
        if replace:
            os.replace(temp,path)
        else:
            os.link(temp,path)
        sync(path.parent)
    finally:
        Path(temp).unlink(missing_ok=True)


def sync(folder):
    fd=os.open(folder,os.O_RDONLY|os.O_DIRECTORY)
    try: os.fsync(fd)
    finally: os.close(fd)


def read_private(path,limit):
    fd=os.open(path,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as stream:
        info=os.fstat(stream.fileno())
        if not stat.S_ISREG(info.st_mode) or info.st_size>limit:
            raise ValueError("Invalid profile file")
        raw=stream.read(limit+1)
        if len(raw)>limit: raise ValueError("Profile too large")
    obj=json.loads(raw)
    body=obj["body"]
    if obj["sha256"]!=digest(body): raise ValueError("Profile checksum mismatch")
    return body


def describe(data):
    return {"settings":sum(len(x) for x in data["settings"].values()),"files":sorted(data["files"]),
            "sha256":digest(data)}


def backup(path,payload=None):
    if payload is None:
        payload=snapshot()
        if snapshot()!=payload: raise RuntimeError("Desktop changed during backup. Retry.")
    validate_payload(payload)
    raw=encode({"body":payload,"sha256":digest(payload)})
    if len(raw)>MAX: raise ValueError("Profile too large")
    if path.resolve().is_relative_to(DATA.resolve()):
        raise ValueError("Save outside the application data directory")
    write_private(path,raw)
    return describe(payload)


def ensure_idle():
    schema=Gio.SettingsSchemaSource.get_default().lookup("org.gnome.shell",True)
    if schema and UUID in Gio.Settings.new_full(schema,None,None).get_strv("enabled-extensions"):
        raise RuntimeError("Turn off the Iseul shell extension first")
    if (DATA/PENDING).exists(): raise RuntimeError("Finish the pending v41 migration first")
    store=settings()
    if any(json.loads(store.get_string(k))!={} for k in SKIP if k.endswith("-backup")):
        raise RuntimeError("Restore terminal integration first")
    for folder in (STATE,DATA):
        folder.mkdir(mode=0o700,parents=True,exist_ok=True)
        if folder.is_symlink() or folder.stat().st_uid!=os.getuid(): raise PermissionError("Unsafe profile folder")


def apply_payload(data,previous):
    # Recheck each file before replacing it. If interrupted, the private
    # recovery journal preserves the previous data and proposed changes.
    current=snapshot()
    for name in LIMITS:
        old=current["files"].get(name)
        new=data["files"].get(name)
        if old not in (new,previous["files"].get(name)): raise RuntimeError("A data file changed")
    # Only touch the keys that differ between the two journal states.
    # An unrelated change (e.g. window size) must survive rollback as well.
    batches=[]
    targets={}
    for schema,desired in data["settings"].items():
        before=previous["settings"][schema]
        values=current["settings"][schema]
        keys={key for key in before.keys() | desired.keys() if before.get(key)!=desired.get(key)}
        targets[schema]=keys
        changed={key for key in keys if values.get(key)!=desired.get(key)}
        if any(values.get(key)!=before.get(key) for key in changed):
            raise RuntimeError("A preference changed")
        if not changed: continue
        store=settings(schema)
        spec=store.props.settings_schema
        store.delay()
        for key in changed:
            if not store.is_writable(key): raise PermissionError(key)
            if key in desired:
                variant=typed(spec,key,desired[key])
                if not store.set_value(key,variant): raise PermissionError(key)
            else: store.reset(key)
        batches.append((schema,store,changed))
    for name in LIMITS:
        old=current["files"].get(name)
        new=data["files"].get(name)
        if new==old: continue
        path=DATA/name
        # Compare only the destination with its already validated snapshot.
        # Re-decoding every list here spawns unrelated task validators per file.
        if read_item(DATA,name)!=(base64.b64decode(old) if old is not None else None):
            raise RuntimeError("A data file changed during restoration")
        if new is None: path.unlink()
        else: write_private(path,base64.b64decode(new),replace=old is not None)
    sync(DATA)
    for schema,store,changed in batches:
        live=settings(schema)  # bypass the delayed values on store
        for key in changed:
            value=live.get_user_value(key)
            if (value.unpack() if value is not None else None)!=current["settings"][schema].get(key):
                raise RuntimeError("A preference changed during restoration. Run recover.")
        store.apply()
    Gio.Settings.sync()
    result=snapshot()
    if result["files"]!=data["files"]:
        raise RuntimeError("Files changed during restore. Run recover.")
    for schema,keys in targets.items():
        for key in keys:
            if result["settings"][schema].get(key)!=data["settings"][schema].get(key):
                raise RuntimeError("Settings changed during restore. Run recover.")
    JOURNAL.unlink()
    sync(STATE)


def restore(path,commit=False,expected=None):
    payload=read_private(path,MAX)
    validate_payload(payload)
    summary=describe(payload)
    if not commit: return {**summary,"mode":"inspect"}
    if expected and expected!=summary["sha256"]: raise ValueError("Selected file changed")
    with profile_lock():
        ensure_idle()
        if JOURNAL.exists(): raise RuntimeError("Finish profile recovery first")
        before=snapshot()
        if before==payload: return {**summary,"mode":"unchanged"}
        safety=STATE/("before-"+datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S-%f")+".dwn")
        backup(safety,before)
        body={"before":before,"after":payload}
        if snapshot()!=before: raise RuntimeError("Desktop changed during restore. Retry.")
        write_private(JOURNAL,encode({"body":body,"sha256":digest(body)}))
        apply_payload(payload,before)
        return {**summary,"mode":"restored","safety":str(safety)}


def recover():
    with profile_lock():
        ensure_idle()
        if not JOURNAL.exists(): return {"mode":"ready"}
        body=read_private(JOURNAL,MAX*2+2048)
        for name in ("before","after"): validate_payload(body[name])
        apply_payload(body["before"],body["after"])
        return {"mode":"recovered"}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=["backup","restore","recover"])
    parser.add_argument("file",nargs="?",type=Path)
    parser.add_argument("--apply",action="store_true")
    parser.add_argument("--expected")
    args=parser.parse_args()
    if args.command=="recover":
        if not args.apply: parser.error("Recovery requires --apply")
        result=recover()
    elif not args.file: parser.error("Choose a local .dwn file")
    elif args.command=="backup":
        with profile_lock(): result=backup(args.file)
    else: result=restore(args.file,args.apply,args.expected)
    print(json.dumps(result,ensure_ascii=False))


if __name__=="__main__":
    try: main()
    except Exception as e:
        print(str(e),file=sys.stderr)
        sys.exit(1)
