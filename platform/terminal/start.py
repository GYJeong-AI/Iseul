#!/usr/bin/python3
"""Start a dedicated GTK3 server without replacing any system D-Bus service."""
import os
from pathlib import Path
import subprocess
import sys
import time
sys.dont_write_bytecode=True
from gi.repository import Gio, GLib
from profiles import ROOT, settings, GATES

APP="io.github.desktopwidgets.Next.Terminal"
MODULE=ROOT/"platform/terminal/compact.so"


def name_taken(bus,name):
    return bus.call_sync("org.freedesktop.DBus","/org/freedesktop/DBus","org.freedesktop.DBus",
        "NameHasOwner",GLib.Variant("(s)",(name,)),None,0,1000,None).unpack()[0]


def run(name,argv):
    s=settings()
    if not all(s.get_boolean(k) for k in GATES):
        raise ValueError("Enable and apply terminal integration in Iseul first.")
    args=["--",*argv] if argv else []
    if name=="ptyxis":
        if s.get_string("ptyxis-theme-backup")=="{}":
            raise ValueError("Open Ptyxis once to create its default profile and enable Iseul.")
        # An existing GtkApplication keeps the CSS it loaded at startup.
        # Use a fresh instance for Iseul's explicit preview/open action, without
        # closing the user's normal windows or retaining a Python helper.
        os.execv("/usr/bin/ptyxis",["ptyxis","--standalone",*args])
    if name!="gnome-terminal": raise ValueError("Choose gnome-terminal or ptyxis")
    if s.get_string("terminal-theme-backup")=="{}":
        raise ValueError("Enable Iseul and configure a default terminal profile.")
    bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
    server=next((path for path in map(Path,("/usr/libexec/gnome-terminal-server",
          "/usr/lib/gnome-terminal/gnome-terminal-server","/usr/lib/gnome-terminal-server"))
          if os.access(path,os.X_OK)),None)
    if not server or not MODULE.is_file(): raise ValueError("The GTK3 terminal component is unavailable.")
    if not name_taken(bus,APP):
        env=os.environ.copy()
        previous=env.get("GTK_MODULES","")
        env.update(DESKTOP_WIDGETS_PREVIOUS_GTK_MODULES=previous,DESKTOP_WIDGETS_SCHEMA_DIR=str(ROOT/"schemas"),
                   GTK_MODULES=os.pathsep.join(item for item in (previous,str(MODULE)) if item))
        proc=subprocess.Popen([str(server),"--app-id="+APP],env=env,stdin=subprocess.DEVNULL,
                              stdout=subprocess.DEVNULL,start_new_session=True)
        deadline=time.monotonic()+5
        while not name_taken(bus,APP):
            if proc.poll() is not None: raise ValueError("GNOME Terminal server could not start")
            if time.monotonic()>deadline: raise ValueError("GNOME Terminal server timed out")
            time.sleep(.045)
    # Ubuntu 24.04's compatibility wrapper starts a *second* server for
    # --app-id. Use the native client directly when the wrapper exists.
    client="/usr/bin/gnome-terminal.real" if os.access("/usr/bin/gnome-terminal.real",os.X_OK) else "/usr/bin/gnome-terminal"
    return subprocess.run([client,"--app-id="+APP,"--window",*args]).returncode


if __name__=="__main__":
    if len(sys.argv)<2: raise SystemExit("Choose gnome-terminal or ptyxis")
    try: raise SystemExit(run(sys.argv[1],sys.argv[2:]))
    except (ValueError,OSError,GLib.Error) as error: raise SystemExit(str(error))
