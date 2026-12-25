#!/usr/bin/python3
"""Interactive user installer for an extracted Iseul build."""
import argparse
from contextlib import contextmanager
import os
from pathlib import Path
import platform
import shlex
import subprocess
import sys
import tempfile
import time

sys.dont_write_bytecode = True
import manage
import doctor

# System packages only. Never turn a package name from a diagnostic into argv.
APT = ("python3-gi", "python3-cairo", "python3-gi-cairo", "gir1.2-gtk-4.0",
       "gir1.2-adw-1", "gir1.2-soup-3.0", "gir1.2-gdkpixbuf-2.0",
       "gir1.2-pango-1.0", "gir1.2-gstreamer-1.0", "gstreamer1.0-plugins-base",
       "gstreamer1.0-plugins-good", "glib-networking")
FEDORA = ("python3-gobject", "python3-cairo", "python3-gobject", "gtk4", "libadwaita",
          "libsoup3", "gdk-pixbuf2", "pango", "gstreamer1", "gstreamer1-plugins-base",
          "gstreamer1-plugins-good", "glib-networking")
ARCH = ("python-gobject", "python-cairo", "python-gobject", "gtk4", "libadwaita",
        "libsoup3", "gdk-pixbuf2", "pango", "gstreamer", "gst-plugins-base",
        "gst-plugins-good", "glib-networking")
APT_CMD = ("/usr/bin/apt-get", "--no-remove", "install")
SYSTEMS = {
    "ubuntu": (APT_CMD, APT), "debian": (APT_CMD, APT),
    "fedora": (("/usr/bin/dnf", "install"), FEDORA),
    "arch": (("/usr/bin/pacman", "-S", "--needed"), ARCH),
}
# Check capabilities instead of assuming a package database equals the runtime.
PROBE = """
import importlib
def available(module, version):
    import gi
    gi.require_version(module, version)
    return importlib.import_module("gi.repository."+module)
def plugins(*names):
    gst = available("Gst","1.0")
    gst.init(None)
    return all(gst.ElementFactory.find(k) for k in names)
checks = [
    lambda: __import__('gi'), lambda: __import__('cairo'),
    lambda: (__import__('gi').require_foreign('cairo'), True),
    lambda: available('Gtk','4.0'), lambda: available('Adw','1'),
    lambda: available('Soup','3.0'), lambda: available('GdkPixbuf','2.0'),
    lambda: available('PangoCairo','1.0'), lambda: available('Gst','1.0'),
    lambda: plugins('playbin','appsink','videoconvert','videoscale'),
    lambda: plugins('matroskademux','vp8dec','qtdemux'),
    lambda: available('Gio','2.0').TlsBackend.get_default().supports_tls(),
]
for i, check in enumerate(checks):
    try: ok = bool(check())
    except (ImportError, ValueError, AttributeError, RuntimeError): ok = False
    print(int(ok))
"""

def probe():
    with tempfile.TemporaryDirectory() as tmp:
        env = dict(PATH='/usr/bin:/bin', HOME=tmp, XDG_CACHE_HOME=tmp, LANG='C.UTF-8')
        result = subprocess.check_output(['/usr/bin/python3','-I','-c',PROBE],
                                         env=env, cwd=tmp, timeout=35, text=True)
    bits = result.splitlines()
    manage.guard(len(bits)==len(APT) and set(bits)<={'0','1'}, 'Cannot verify dependencies')
    return [b=='1' for b in bits]


def packages(system, status, media):
    if system not in SYSTEMS:
        return []
    cmd, names = SYSTEMS[system]
    missing = list(dict.fromkeys(n for i,n in enumerate(names)
                                 if not status[i] and (media or i not in (8,9,10))))
    return ['/usr/bin/sudo','--',*cmd,*missing] if missing else []


def confirm(message):
    try:
        return input(message+' [y/N] ').strip().lower() in ('y','yes')
    except EOFError:
        return False


def shell_state():
    # Match Studio's GetExtensionInfo query. This works without the separate
    # Extensions application and does not parse localized command output.
    from gi.repository import Gio, GLib
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION,None)
        info = bus.call_sync('org.gnome.Shell','/org/gnome/Shell',
                             'org.gnome.Shell.Extensions','GetExtensionInfo',
                             GLib.Variant('(s)',(manage.EXT,)),GLib.VariantType.new('(a{sv})'),
                             Gio.DBusCallFlags.NO_AUTO_START,2000,None).unpack()[0]
        return int(info.get('state',99))
    except GLib.Error:
        return None


def wait_state(active):
    expected = (1,) if active else (2,6)
    deadline = time.monotonic()+5
    while shell_state() not in expected:
        if time.monotonic() >= deadline:
            raise RuntimeError('Cannot confirm Iseul state. Check Extensions and log in again.')
        time.sleep(.1)


@contextmanager
def pause_extension(manager, settings):
    # Only edit our UUID. The enable CLI would append it after other extensions.
    from gi.repository import Gio
    key = 'enabled-extensions'
    original = list(settings.get_strv(key)) if settings else []
    if manage.EXT not in original:
        yield
        return

    def write(items):
        manage.guard(settings.set_strv(key, items), 'Cannot change GNOME extension settings.')
        Gio.Settings.sync()

    state = shell_state()
    manage.guard(state in (1,2,3,4,6,99), 'Cannot inspect a stable Iseul state. Retry or disable it in Extensions.')
    active = state == 1
    index = original.index(manage.EXT)
    try:
        write([uuid for uuid in original if uuid != manage.EXT])
        if active:
            wait_state(False)
        yield
    finally:
        if manager.target.exists():
            current = list(settings.get_strv(key))
            if manage.EXT not in current:
                current.insert(index, manage.EXT)
                write(current)
            if active:
                wait_state(True)


def change(manager, action, before, source):
    from gi.repository import Gio
    schemas = Gio.SettingsSchemaSource.get_default()
    schema = schemas and schemas.lookup('org.gnome.shell', True)
    settings = Gio.Settings.new_full(schema, None, None) if schema else None

    def pause(current):
        manage.guard(current == before, 'Installation changed. Run again.')
        return pause_extension(manager, settings)

    return manager.switch(action,source,pause=pause)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action',nargs='?',default='auto',
                        choices=('auto','check','install','update','rollback','recover','remove'))
    parser.add_argument('--media',action='store_true',help='Include GStreamer base and common codecs')
    args = parser.parse_args()
    manage.guard(os.geteuid()!=0,'Run as your desktop user without sudo.')
    system = platform.freedesktop_os_release()
    distro = system.get('ID','')
    print('Iseul 1.0.0 ·',system.get('PRETTY_NAME',distro))
    manager = manage.Deployer(os.getenv('XDG_DATA_HOME') or Path.home()/'.local/share')
    manager.check_entry()
    before = manager.current()
    action = args.action
    if manager.journal.exists() or manager.journal.is_symlink():
        manage.guard(action=='recover','Interrupted operation. Run ./install.py recover first.')
    if action=='auto':
        action = 'update' if before else 'install'
    if action=='install':
        manage.guard(not before,'Already installed. Use ./install.py update.')
    if action=='update':
        manage.guard(before,'Not installed. Use ./install.py.')
    source = manage.DEFAULT
    if action=='rollback':
        for name in manager.releases_list():
            source = manager.releases/name
            if manage.verify(source)!=before:
                break
        else:
            raise ValueError('No previous build available.')
    cmd = []
    needs_runtime = action not in ('remove','recover')
    if needs_runtime:
        manage.guard(source.is_dir(),'Extract the Linux release archive or build the source first.')
        meta = manage.verify(source)
        report = doctor.diagnose(source,meta)
        errors = [r for r in report['checks'] if r['status']=='FAIL']
        for row in errors:
            print(row['check'],row['value'])
        manage.guard(all(r['check']=='GTK / Python' for r in errors),
                     'Unsupported or incomplete system. Run ./manage.py doctor.')
        status = probe()
        cmd = packages(distro,status,args.media)
        if not all(status[8:11]) and not args.media:
            print('Optional media components missing. Use --media for video support.')
        if distro not in SYSTEMS:
            print('No automatic package installation for this OS.')
        manage.guard(not errors or cmd,'Install missing dependencies manually.')
        print('Build:',meta['sha256'][:12])
    if cmd:
        print('System packages (may include dependencies):',shlex.join(cmd))
        manage.guard(action=='check' or all(os.access(p,os.X_OK) for p in (cmd[0],cmd[2])),
                     'Package manager or sudo unavailable. Ask your administrator.')
    elif needs_runtime:
        print('No system package changes planned.')
    if action=='check':
        return int(bool(cmd))
    if needs_runtime and status[0]:
        manage.guard_idle(check_extension=False)
    print('Action:',action,'·',manager.target)
    print('Close Iseul settings and dedicated terminals. Active Iseul will pause during changes.')
    print('User data and system packages are retained on removal.')
    if not confirm('Proceed? / 계속할까요? / 続行しますか？ / 继续？'):
        print('Cancelled.')
        return 1
    if cmd:
        subprocess.run(cmd,cwd='/',check=True)
        manage.guard(not packages(distro,probe(),args.media),'Dependencies still missing. Run ./manage.py doctor.')
    if needs_runtime:
        doctor.preflight(source,meta)
    result = change(manager,action,before,source)
    print('Iseul:',result['action'])
    if manager.target.exists():
        print('Open Extensions → Iseul. If missing or still using the previous version, log out and back in.')
    return 0


if __name__=='__main__':
    try:
        sys.exit(main())
    except (OSError,ValueError,RuntimeError,ImportError,subprocess.SubprocessError,KeyboardInterrupt) as exc:
        print('Iseul:',exc or 'Interrupted',file=sys.stderr)
        sys.exit(1)
