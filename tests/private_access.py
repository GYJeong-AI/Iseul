#!/usr/bin/python3
"""Start a session-local AT-SPI broker alongside the private test bus.

Keep the security policy of both systems intact. A broker in the guest
cannot query the host kernel's read-only AppArmor mount. The standard
host broker can, and listens inside the temporary account's runtime dir.
"""
import os,subprocess,sys
from pathlib import Path
from gi.repository import Gio,GLib

def main():
    directory=Path(os.environ['DWN_LAB'])
    assert Path.home()==directory/'user' and (directory/'session-bus').is_socket()
    assert os.environ['DBUS_SESSION_BUS_ADDRESS'].startswith('unix:path='+str(directory/'session-bus'))
    assert os.environ['XDG_RUNTIME_DIR']==str(directory/'runtime')
    # Either the complete workstation is in bwrap, or the same dedicated
    # session runner starts a native headless Shell with minimal services.
    if sys.argv[1]!='bwrap':
        expected=Path(__file__).resolve().with_name('session.py')
        assert sys.argv[1:]==['/usr/bin/python3','-B',str(expected),'--inside',str(directory)]
        assert directory.parent==Path('/tmp') and directory.name.startswith('dwn-lab-')
        assert not any(name in os.environ for name in ('DISPLAY','WAYLAND_DISPLAY'))
    os.environ['DBUS_SYSTEM_BUS_ADDRESS']=os.environ['DBUS_SESSION_BUS_ADDRESS']
    service=subprocess.Popen(['/usr/libexec/at-spi-bus-launcher'])
    try:
        bus=Gio.bus_get_sync(Gio.BusType.SESSION,None)
        for n in range(70):
            try:
                address=bus.call_sync('org.a11y.Bus','/org/a11y/bus','org.a11y.Bus','GetAddress',
                    None,None,0,3500,None).unpack()[0]
                if address: break
            except GLib.Error:
                GLib.usleep(25000)
        else: raise RuntimeError('No private AT-SPI broker')
        if not address.startswith('unix:path='+str(directory/'runtime')+'/'):
            raise ValueError('Unexpected test accessibility bus location')
        print('Private accessibility socket available',flush=True)
        return subprocess.run(sys.argv[1:]).returncode
    finally:
        if service.poll() is None:
            service.terminate()
            service.wait(timeout=4)
if __name__=='__main__':
    raise SystemExit(main())
