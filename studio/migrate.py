#!/usr/bin/python3
"""Copy legacy values into a new, empty Iseul profile. Never write to v41."""
import argparse
import subprocess
import hashlib
import json
import os
from pathlib import Path
import stat
import sys
import tempfile
sys.dont_write_bytecode=True

from gi.repository import GLib, Gio
from workspace import DATA, INTERNAL, MATERIAL, SURFACES, UI, UUID, ROOT, profile_lock, settings, typed

LEGACY="org.gnome.shell.extensions.desktop-widgets"
MANAGER="io.github.desktopwidgets.Manager"
LIMITS={"tasks.json":8*1024*1024,"library.json":128*1024,"music-links.json":1024*1024}
PENDING=".import-pending"


def check_data(name,raw):
    if name not in LIMITS or len(raw)>LIMITS[name]: raise ValueError("Invalid profile file")
    if name=="music-links.json":
        # Legacy-only bytes. Never reinterpret or rewrite links.
        json.loads(raw)
        return
    engine=ROOT/"dw-tasks"
    if not engine.is_file() and (ROOT/"planner/Cargo.toml").is_file():
        engine=ROOT/"build"/UUID/"dw-tasks"
    # The exact same decoder enforces the same persisted format in every
    # code path. A migration never advances if it would create unreadable data.
    try:
        reply=subprocess.run([engine,"--check",name],input=raw,capture_output=True,
                             check=True,timeout=15)
        if json.loads(reply.stdout)!={"valid":True}:raise ValueError(name)
    except (OSError,subprocess.SubprocessError) as exc:
        raise ValueError("Profile validation unavailable") from exc


def read_item(path,name):
    """Read a bounded regular profile file. Decoding belongs to the caller."""
    limit=LIMITS[name]
    if path.is_symlink():
        raise ValueError("Symlinked data directory")
    target=path/name
    try:
        info=target.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_size>limit:
        raise ValueError(name)
    fd=os.open(target,os.O_RDONLY|os.O_NOFOLLOW|os.O_NONBLOCK)
    with os.fdopen(fd,"rb") as stream:
        opened=os.fstat(fd)
        if not os.path.samestat(info,opened) or not stat.S_ISREG(opened.st_mode):
            raise ValueError("Profile item changed while opening")
        raw=stream.read(limit+1)
    if len(raw)>limit:
        raise ValueError(name)
    return raw


def files_from(path):
    found={}
    for name in LIMITS:
        raw=read_item(path,name)
        if raw is not None:
            check_data(name,raw)
            found[name]=raw
    return found


def snapshot():
    previous=settings(LEGACY,True)
    manager=settings(MANAGER,True)
    values={}
    linked=[]
    for key in previous.props.settings_schema.list_keys():
        if key in INTERNAL:
            continue
        values[key]=previous.get_value(key).unpack()
    # Explicitly materialize v41 values so subsequent default changes do
    # not silently recolor a user's desktop.
    for group in SURFACES:
        if all(values.get(group+"-"+suffix,values.get("common-"+suffix))==values.get("common-"+suffix)
               for suffix in MATERIAL):
            linked.append(group)
    values["linked-appearance"]=linked
    values["terminal-integration"]=False
    if not previous.get_boolean("terminal-dark-migrated") and values["terminal-theme-enabled"]:
        mode=values["terminal-theme-mode"]
        if mode=="inherit":
            mode=values["theme-color-mode"]
        if (values["terminal-style"]=="liquid" or mode=="light" or
            (mode=="system" and Gio.Settings.new("org.gnome.desktop.interface").get_string("color-scheme")!="prefer-dark")):
            values["terminal-transparency"]=values["terminal-light-transparency"]
    values["terminal-theme-mode"]="dark"
    state={}
    for key in manager.props.settings_schema.list_keys():
        value=manager.get_value(key).unpack()
        if key in ("reduce-effects","ui-language"):
            values[key]=value
        else:
            state[key]=value
    assets=files_from(DATA.parent/"desktop-widgets")
    digest=hashlib.sha256(json.dumps([values,state],sort_keys=True,allow_nan=False).encode())
    for name,raw in sorted(assets.items()):
        digest.update(name.encode())
        digest.update(raw)
    return values,state,assets,digest.hexdigest()


def migrate(apply=False,expected=None):
    values,state,assets,identity=snapshot()
    store=settings()
    ui=settings(UI)
    groups=[(store,values),(ui,state)]
    for target,items in groups:
        for key,value in items.items():
            typed(target.props.settings_schema,key,value)
    source=bool(assets) or (DATA.parent/"gnome-shell/extensions/desktop-widgets@local/metadata.json").is_file()
    for schema in (LEGACY,MANAGER):
        old=settings(schema,True)
        source=source or any(old.get_user_value(k) is not None for k in old.props.settings_schema.list_keys())
    summary={"settings":len(values),"manager":len(state),"files":sorted(assets),"mode":"inspect",
             "sha256":identity,"available":source}
    if expected and identity!=expected:
        raise RuntimeError("v41 changed while reading. Retry.")
    if not apply:
        # No writes, no private values or media paths in the inspection report.
        # Repeat all decisions under the profile lock upon confirmed import.
        pending=DATA/PENDING
        if store.get_string("migration-id")==identity: destination="same"
        elif any(store.get_user_value(key) is not None for key in store.props.settings_schema.list_keys()):
            destination="used"
        elif DATA.is_symlink() or pending.is_symlink(): destination="unsafe"
        elif DATA.exists() and not pending.is_file(): destination="used"
        elif DATA.exists(): destination="pending"
        else: destination="unused"
        return {**summary,"destination":destination}
    if not source and not (DATA/PENDING).is_file():
        raise RuntimeError("No Desktop Widgets v41 profile found")
    with profile_lock():
        if UUID in Gio.Settings.new("org.gnome.shell").get_strv("enabled-extensions"):
            raise RuntimeError("Disable Iseul before importing")
        pending=DATA/PENDING
        if DATA.is_symlink() or pending.is_symlink():
            raise RuntimeError("Unsafe destination")
        if store.get_string("migration-id")==identity:
            pending.unlink(missing_ok=True)
            return {**summary,"mode":"already imported"}
        if any(store.get_user_value(key) is not None for key in store.props.settings_schema.list_keys()):
            raise RuntimeError("Iseul already has settings. Import requires an unused destination.")
        if DATA.exists():
            if not pending.exists() or pending.read_text()!=identity or files_from(DATA)!=assets:
                raise RuntimeError("Existing or changed Iseul files. Import stopped.")
        else:
            DATA.parent.mkdir(parents=True,exist_ok=True)
            with tempfile.TemporaryDirectory(dir=DATA.parent,prefix=".dw-import-") as tmp:
                folder=Path(tmp)
                for name,raw in assets.items():
                    (folder/name).write_bytes(raw)
                    (folder/name).chmod(0o600)
                (folder/PENDING).write_text(identity)
                if snapshot()[3]!=identity:
                    raise RuntimeError("v41 changed while reading. Retry.")
                folder.rename(DATA)
        if snapshot()[3]!=identity:
            # This also guards a resumed copy. Retain the marker and original
            # files on a mismatch; never discard changes in the destination.
            raise RuntimeError("v41 changed while reading. Retry.")
        # Stage both sets before writing. UI geometry is independently
        # recoverable on a retry, the main transaction includes its commit id.
        values["migration-id"]=identity
        for target,items in groups:
            target.delay()
            for key,value in items.items():
                if target is ui and ui.get_user_value(key) is not None:
                    continue
                if not target.set_value(key,typed(target.props.settings_schema,key,value)):
                    raise PermissionError(key)
        ui.apply()
        store.apply()
        Gio.Settings.sync()
        if settings().get_string("migration-id")!=identity:
            raise RuntimeError("Import commit pending. Retry with the same source.")
        pending.unlink()
        return {**summary,"mode":"copied"}


if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("--apply",action="store_true")
    parser.add_argument("--expected")
    args=parser.parse_args()
    print(json.dumps(migrate(args.apply,args.expected)))
