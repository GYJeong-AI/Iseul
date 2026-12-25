#!/usr/bin/python3
"""Static Wayland surface, repeatable high-frequency edges, no host profile."""
import os,sys,gi
gi.require_version('Gtk','4.0')
from gi.repository import Gtk,Gio,Gdk,GLib
mode=sys.argv[3] if len(sys.argv)>3 else ''
transparent=mode=='transparent'
assert os.environ.get('DWN_LAB')==os.path.dirname(os.environ.get('HOME',''))
assert os.environ.get('WAYLAND_DISPLAY')=='next-lab' or (os.environ.get('DWN_PRIVATE_DAEMON') and
    os.environ.get('DWN_X11')=='1' and os.environ['DISPLAY'].startswith(':'))
def paint(_area,c,w,h):
    if mode in ('light','dark','ocean','lemon'):
        c.set_source_rgb(*{'light':(.95,.95,.95),'dark':(.1,.1,.1),
                           'ocean':(.08,.54,.96),'lemon':(.99,.74,.03)}[mode])
        c.paint()
        return
    if transparent:
        c.set_source_rgba(.07,.16,.32,.38)
        c.paint()
        return
    for x in range(0,w,16):
        c.set_source_rgb(*((.12,.42,.88) if x%32 else (.94,.78,.23)))
        c.rectangle(x,0,16,h)
        c.fill()
    c.set_source_rgb(.21,.27,.39)
    c.rectangle(w-228,48,211,72)
    c.fill()
    for i in range(3):
        c.set_source_rgb(.74,.88,.97)
        c.arc(w-43-40*i,84,9,0,6.283)
        c.fill()
def active(app):
    win=Gtk.ApplicationWindow(application=app,decorated=False,title='Optical test window')
    win.set_default_size(*[int(x) for x in sys.argv[1:3]])
    content=Gtk.DrawingArea()
    if mode=='tall':
        # Fix the client to the requested sample height even when the work
        # area is shorter because the dock reserves part of the screen.
        content.set_size_request(-1,int(sys.argv[2]))
    if mode:
        css=Gtk.CssProvider()
        # A movie has no paintable until the decoder produces its first frame.
        # Give the opaque video a real backing on the initial configure. An
        # empty transparent tree led GTK to commit without attaching a buffer.
        fill=b'#000' if mode=='movie' else b'transparent'
        css.load_from_data(b'window { background:'+fill+b'; border:0; box-shadow:none; }')
        Gtk.StyleContext.add_provider_for_display(Gdk.Display.get_default(),css,800)
    content.set_draw_func(paint)
    if os.environ.get('DWN_X11')=='1':
        gesture=Gtk.GestureClick()
        def clicked(control,n,x,y):
            with open(os.environ['DWN_LAB']+'/result/client-clicks.txt','a') as log:
                print(float(x),float(y),file=log)
        gesture.connect('released',clicked)
        content.add_controller(gesture)
    if mode=='browser':
        gi.require_version('WebKit','6.0')
        from gi.repository import WebKit
        view=WebKit.WebView(network_session=WebKit.NetworkSession.new_ephemeral())
        view.connect('load-changed',lambda _,event: win.set_title('Local WebKit') if event==WebKit.LoadEvent.FINISHED else None)
        with open(os.path.join(os.environ['DWN_SOURCE'],'tests','firefox-page.html')) as f:
            markup=f.read()
        view.load_html(markup,GLib.filename_to_uri(os.environ['DWN_LAB']+'/',None))
        win.set_child(view)
    elif mode=='movie':
        source=Gtk.MediaFile.new()
        widget=Gtk.Picture.new_for_paintable(source)
        widget.set_content_fit(Gtk.ContentFit.FILL)
        win.set_child(widget)
        def update(stream,_):
            win.set_title('Frame '+str(stream.get_timestamp()))
        handle=source.connect('notify::timestamp',update)
        closing=False
        def cleanup(_):
            nonlocal closing
            if closing:return True
            closing=True
            source.disconnect(handle)
            source.pause()
            # Let GTK dispatch the pending stream and paintable events while
            # its main context, window and media surfaces are still valid.
            def detach():
                widget.set_paintable(None)
                source.clear()
                def finish():
                    win.destroy()
                    return GLib.SOURCE_REMOVE
                GLib.timeout_add(240,finish)
                return GLib.SOURCE_REMOVE
            GLib.timeout_add(140,detach)
            return True
        win.connect('close-request',cleanup)
        # Let the toplevel submit its background first. Set mute only after
        # opening the file, once GtkMediaFile has a GstPlay backend.
        first=None
        def begin_movie(widget,clock):
            nonlocal first
            if closing:return GLib.SOURCE_REMOVE
            if first is None or not win.get_mapped():
                first=clock.get_frame_counter()
                return GLib.SOURCE_CONTINUE
            if clock.get_frame_counter()==first:return GLib.SOURCE_CONTINUE
            source.set_filename(os.environ['DWN_LAB']+'/video.webm')
            source.set_muted(True)
            source.set_loop(True)
            source.play()
            return GLib.SOURCE_REMOVE
        win.add_tick_callback(begin_movie)
    else:
        win.set_child(content)
    win.present()
    if mode=='change':
        def change():
            global transparent
            transparent=True
            content.queue_draw()
            return False
        GLib.timeout_add(1950,change)
app=Gtk.Application(application_id='org.dwn.Fixture',flags=Gio.ApplicationFlags.NON_UNIQUE)
app.connect('activate',active)
sys.exit(app.run([]))
