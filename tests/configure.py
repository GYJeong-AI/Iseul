#!/usr/bin/python3
"""GTK paint timestamps for a disposable display and synthetic delay control."""
from pathlib import Path
import os,time,sys,json
root=Path(sys.argv[1])
lab=Path(os.environ['DWN_LAB'])
assert root.is_relative_to(lab) and Path.home()==lab/'user'
assert os.getenv("DWN_PRIVATE_DAEMON") and os.environ['WAYLAND_DISPLAY']=='next-lab'
sys.path.insert(0,str(root/'studio'))
started=time.monotonic_ns()/1e6
def note(tag,**meta):
    print(json.dumps(dict(time=time.monotonic_ns()/1e6,tag=tag,**meta)),flush=True)
note('init')
kind=sys.argv[2]
if kind in ('studio','intro','reveal','sidebar','scene'):
    from main import App,GLib,Adw,Gtk,Studio
    app=App()
    if kind!='studio':
        original=Studio.__init__
        def prepare(self,*args):
            original(self,*args)
            if kind=='intro':
                box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
                box.append(Adw.HeaderBar())
                title=Gtk.Label(label="Desktop Widgets Next",css_classes=["title-1"],vexpand=True)
                box.append(title)
                self.set_content(box)
                def restore(): self.set_content(self.toastarea)
            elif kind=='sidebar':
                self.stack.set_opacity(0)
                def restore():self.stack.set_opacity(1)
            elif kind=='reveal':
                self.split.set_opacity(0)
                def restore(): self.split.set_opacity(1)
            else:
                self.preview.set_opacity(0)
                def restore(): self.preview.set_opacity(1)
            def begin(w):
                clock=w.get_frame_clock()
                def finish(_):
                    clock.disconnect(signal)
                    def done():
                        restore()
                        note("reveal")
                        return False
                    GLib.idle_add(done,priority=GLib.PRIORITY_HIGH_IDLE)
                signal=clock.connect_after('after-paint',finish)
            self.connect('map',begin)
        Studio.__init__=prepare
else:
    import gi
    gi.require_version("Adw","1")
    from gi.repository import GLib,Gtk,Adw
    app=Adw.Application(application_id="local.dwn.Probe")
    def window(app):
        win=Adw.ApplicationWindow(application=app,title="Control")
        win.set_default_size(1120,760)
        box=Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        box.append(Adw.HeaderBar())
        area=Gtk.DrawingArea(hexpand=True,vexpand=True)
        delayed=False
        def draw(*_):
            nonlocal delayed
            if kind=='slow' and not delayed:
                delayed=True
                note('artificial-delay-start')
                time.sleep(4.8)
                note('artificial-delay-end')
        area.set_draw_func(draw)
        box.append(area)
        win.set_content(box)
        win.present()
    app.connect('activate',window)
note('imported')
def observe(app,win):
    note('window-added')
    def watch(w):
        note('mapped')
        clock=w.get_frame_clock()
        def before(fc):
            if fc.get_frame_counter()<6:note('before-paint',frame=fc.get_frame_counter())
        def after(fc):
            if fc.get_frame_counter()<6:note('after-paint',frame=fc.get_frame_counter())
        clock.connect('before-paint',before)
        clock.connect_after('after-paint',after)
    win.connect_after('map',watch)
    def ready(w):
        note('realized',renderer=type(w.get_renderer()).__name__)
    win.connect_after('realize',ready)
    win.connect('notify::is-active',lambda w,_:note('active',value=w.is_active()))
app.connect('window-added',observe)
note('run')
GLib.timeout_add_seconds(23,lambda *_:app.quit())
sys.exit(app.run([sys.argv[0]]))
