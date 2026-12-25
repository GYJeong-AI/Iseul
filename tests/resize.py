#!/usr/bin/python3
"""Standalone resize control. No imports from Desktop Widgets."""
import os,sys,time
from pathlib import Path
base=Path(os.environ['DWN_LAB'])
assert os.environ.get('DWN_PRIVATE_DAEMON') and Path.home()==base/'user'
assert os.environ['XDG_RUNTIME_DIR']==str(base/'runtime')
x11=os.environ.get('DWN_X11')=='1'
if x11: assert os.environ['DISPLAY'].startswith(':')
else: assert os.environ['WAYLAND_DISPLAY']=='next-lab' and not os.environ.get('DISPLAY')
sizes=[(980,660),(512,566),(1120,740),(616,620),(980,660)]
mode=sys.argv[1]

def state(w,h):
    print('SIZE',time.time_ns()/1e6,w,h,flush=True)

if mode=='xlib':
    assert x11
    import ctypes as c
    X=c.CDLL("libX11.so.6")
    X.XOpenDisplay.restype=c.c_void_p
    X.XDefaultRootWindow.restype=c.c_ulong
    X.XCreateSimpleWindow.restype=c.c_ulong
    d=c.c_void_p(X.XOpenDisplay(None))
    assert d
    root=c.c_ulong(X.XDefaultRootWindow(d))
    w=c.c_ulong(X.XCreateSimpleWindow(d,root,35,61,980,660,0,0,0xe6edf5))
    X.XStoreName(d,w,b'Control-xlib')
    X.XMapWindow(d,w)
    try:
        for width,height in sizes:
            state(width,height)
            X.XResizeWindow(d,w,width,height)
            X.XSync(d,False)
            time.sleep(.88)
    finally:
        X.XDestroyWindow(d,w)
        X.XCloseDisplay(d)
else:
    import gi
    gi.require_version('Gtk','4.0')
    from gi.repository import GLib,Gtk
    if mode=='gtk':
        win=Gtk.Window()
        win.set_child(Gtk.Label(label='GTK'))
    elif mode=='adw':
        gi.require_version('Adw','1')
        from gi.repository import Adw
        Adw.init()
        win=Adw.Window()
        win.set_content(Gtk.Label(label='Adwaita'))
    else:raise ValueError(mode)
    loop=GLib.MainLoop()
    win.set_title('Control-'+mode)
    def change():
        if not sizes:
            loop.quit()
            return False
        width,height=sizes.pop(0)
        state(width,height)
        win.set_default_size(width,height)
        return True
    change()
    win.present()
    GLib.timeout_add(880,change)
    loop.run()
    win.destroy()
