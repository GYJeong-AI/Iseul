#!/usr/bin/python3
"""Send a click or a drag through the X server in our ephemeral Xvfb only."""
import ctypes as c
import os,sys,time
from pathlib import Path
base=Path(os.environ["DWN_LAB"])
if not (os.environ.get("DWN_PRIVATE_DAEMON")=="1" and os.environ.get("DWN_X11")=="1" and
        os.environ["DISPLAY"].startswith(":") and Path.home()==base/"user" and
        (base/"session-bus").is_socket() and (Path("/usr/bin/Xvfb")).exists() and
        any(d.name.isdigit() and (d/"comm").exists() and (d/"comm").read_text().strip()=="Xvfb"
            for d in Path("/proc").iterdir())):
    raise RuntimeError("Not the isolated X11 lab")
X=c.CDLL("libX11.so.6")
test=c.CDLL("libXtst.so.6")
X.XOpenDisplay.restype=c.c_void_p
d=c.c_void_p(X.XOpenDisplay(None))
if not d:raise RuntimeError("No Xvfb display")
def move(x,y):
    assert test.XTestFakeMotionEvent(d,0,x,y,c.c_ulong(0))
    X.XFlush(d)
    time.sleep(.061)
def button(state):
    assert test.XTestFakeButtonEvent(d,1,int(state),c.c_ulong(0))
    X.XFlush(d)
args=[int(v) for v in sys.argv[1:]]
assert len(args) in (2,5)
move(*args[:2])
button(True)
try:
    if len(args)>2:
        time.sleep(args[4]/1000)
        move(*args[2:4])
    time.sleep(.084)
finally:
    button(False)
    X.XSync(d,False)
    X.XCloseDisplay(d)
