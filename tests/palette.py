"""Real GTK colour-mode preview vs commit. Only invoked by isolated gtk_driver.py."""
def scenario(d):
    from gi.repository import Gio
    import os
    from pathlib import Path
    assert d.LAB/'user'==Path.home() and Path(os.environ["XDG_DATA_HOME"])==d.LAB/'data'
    w=d.app.get_active_window()
    ok=d.ok
    get=w.store.get_string
    terminal=get('terminal-style')
    w.nav.emit('row-activated',w.nav_items['appearance'])
    yield 1000
    original=os.getenv('DWN_REFERENCE_BUILD')=='1'
    def stable(dark,tag,native=False):
        if original:
            ok(w.style.get_dark()==dark,tag+' native brightness')
            ok(get('terminal-style')==terminal,tag+' preserves terminal')
            return
        ok(w.app_dark()==dark and w.has_css_class('dwn-dark')==dark,tag+' app mode')
        ok(not w.brightness_source and not w.brightness.tick and not w.brightness.layer,tag+' released')
        ok(get('terminal-style')==terminal,tag+' preserves terminal')
        if native:
            ok(w.style.get_dark()==dark and w.palette.provider is None,tag+' native and cache free')
    def set_app(index):
        d.action(w,'app-color-mode',index)
    for i,mode in [(3,'dark'),(2,'light')]:
        before=get('app-color-mode')
        set_app(i)
        yield 850
        stable(i==3,'preview '+mode)
        ok(before==get('app-color-mode'),'edit pending')
        yield from d.mark(w,'preview-'+mode)
        d.click(w.apply_button)
        yield 800
        ok(get('app-color-mode')==mode,'saved '+mode)
        stable(i==3,'saved '+mode,True)
        yield from d.mark(w,'applied-'+mode)
    if original:
        w.close()
        return
    d.action(w,'theme-color-mode','dark')
    yield 480
    ok(w.dark('calendar') and not w.app_dark(),'independent desktop and app')
    set_app(0)
    yield 770
    stable(True,'inherited')
    yield from d.mark(w,'inherited')
    for i in [2,3,2,1,3,1,3,2,3]:
        set_app(i)
        yield 32
    yield 720
    stable(True,'rapid')
    w.cancel()
    yield 790
    stable(False,'cancel',True)
    yield from d.mark(w,'cancel')
    set_app(1)
    yield 680
    interface=w.desktop_interface
    initial=interface.get_string('color-scheme')
    for mode in ('prefer-dark','prefer-light'):
        interface.set_string('color-scheme',mode)
        yield 985
        stable(mode=='prefer-dark','system '+mode)
    interface.set_string('color-scheme',initial)
    yield 630
    w.cancel()
    yield 580
    gtk=w.get_settings()
    motions=gtk.get_property('gtk-enable-animations')
    gtk.set_property('gtk-enable-animations',False)
    set_app(3)
    stable(True,'reduced motion')
    w.cancel()
    yield 460
    gtk.set_property('gtk-enable-animations',motions)
    a11y=Gio.Settings.new('org.gnome.desktop.a11y.interface')
    a11y.set_boolean('high-contrast',True)
    yield 780
    set_app(3)
    yield 680
    d.record['high_contrast']=w.style.get_high_contrast()
    if w.style.get_high_contrast():
        stable(True,'high contrast',True)
        yield from d.mark(w,'high-contrast')
    w.cancel()
    a11y.set_boolean('high-contrast',False)
    yield 850
    stable(False,'end',True)
    w.close()
