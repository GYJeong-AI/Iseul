#!/usr/bin/python3
"""Read only the disposable studio PID on the private AT-SPI desktop."""
import sys,os,json,gi
from pathlib import Path
from gi.repository import Gio,GLib
lab=Path(os.environ["DWN_LAB"])
assert Path.home()==lab/"user" and os.environ["XDG_RUNTIME_DIR"]==str(lab/"runtime")
bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
address=bus.call_sync("org.a11y.Bus","/org/a11y/bus","org.a11y.Bus","GetAddress",
    None,None,0,1600,None).unpack()[0]
assert address.startswith("unix:path="+str(lab/"runtime")+"/")
gi.require_version("Atspi","2.0")
from gi.repository import Atspi
Atspi.init()
def children(item):
    for i in range(min(500,item.get_child_count())):
        child=item.get_child_at_index(i)
        if child: yield child
rows=[]
def visit(node,depth):
    if depth>36 or len(rows)>1300:return
    role=node.get_role_name()
    states=node.get_state_set()
    rows.append(dict(role=role,name=node.get_name(),level=depth,
        focus=states.contains(Atspi.StateType.FOCUSABLE),
        active=states.contains(Atspi.StateType.SENSITIVE),
        visible=states.contains(Atspi.StateType.VISIBLE)))
    for child in children(node):visit(child,depth+1)
# Both private buses live outside the guest PID namespace. Resolve the
# current application owner there instead of comparing a guest PID with
# the broker's host PID. On a single namespace, check the launch PID too.
pid=bus.call_sync("org.freedesktop.DBus","/org/freedesktop/DBus","org.freedesktop.DBus",
    "GetConnectionUnixProcessID",GLib.Variant("(s)",("io.github.desktopwidgets.Next",)),
    GLib.VariantType.new("(u)"),Gio.DBusCallFlags.NONE,1800,None).unpack()[0]
if not os.environ.get("DWN_PRIVATE_DAEMON"):assert pid==int(sys.argv[1])
for instance in children(Atspi.get_desktop(0)):
    if instance.get_process_id()==pid:visit(instance,0)
(lab/"result"/("atspi-"+sys.argv[2]+".json")).write_text(json.dumps(rows,ensure_ascii=False,indent=2))
print(len(rows),"nodes")
Atspi.exit()
sys.exit(0 if rows else 1)
