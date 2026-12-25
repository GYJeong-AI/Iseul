#!/usr/bin/python3
"""A disposable local freedesktop notification. Only the test bus is accepted."""
import os
from pathlib import Path
from gi.repository import Gio, GLib

lab=Path(os.environ['DWN_LAB'])
if (not lab.name.startswith('dwn-lab-') or Path.home()!=lab/'user' or
        Path(GLib.get_user_runtime_dir())!=lab/'runtime' or
        os.environ['DBUS_SESSION_BUS_ADDRESS']!=os.environ['DBUS_SYSTEM_BUS_ADDRESS']):
    raise SystemExit('Private test environment required')
bus=Gio.bus_get_sync(Gio.BusType.SESSION)
service='org.freedesktop.Notifications'
path='/org/freedesktop/Notifications'
loop=GLib.MainLoop()

def call(op, args=None):
    return bus.call_sync(service,path,service,op,args,None,Gio.DBusCallFlags.NONE,5000,None).unpack()

def invoked(_bus,sender,obj,interface,event,args):
    n,value=args.unpack()
    if n==notification:
        print(value,flush=True)
        loop.quit()

print(call('GetCapabilities'),flush=True)
sub=bus.signal_subscribe(service,service,'ActionInvoked',path,None,Gio.DBusSignalFlags.NONE,invoked)
hints={'transient':GLib.Variant('b',True),'suppress-sound':GLib.Variant('b',True),'urgency':GLib.Variant('y',2)}
notification,=call('Notify',GLib.Variant('(susssasa{sv}i)',('Workspace',0,'dialog-information-symbolic',
    '새 알림  ·  Workspace','창을 옮겨 배경을 확인합니다.',['confirm','확인'],hints,14000)))
GLib.timeout_add(15000,loop.quit)
try:
    loop.run()
finally:
    bus.signal_unsubscribe(sub)
    call('CloseNotification',GLib.Variant('(u)',(notification,)))

