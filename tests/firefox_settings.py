"""Exercise the shipped GTK page and its subprocess against a disposable profile."""
import fcntl
import os
import subprocess
from pathlib import Path

def scenario(d):
    from main import Gtk
    lab=d.LAB
    assert lab/'user'==Path.home() and Path(os.environ["XDG_DATA_HOME"])==lab/'data'
    w=d.app.get_active_window()
    click,ok=d.click,d.ok
    base=Path.home()/'.mozilla/firefox'
    assert not base.exists()
    def settled():
        for _ in range(120):
            if w.firefox and w.firefox.refresh.get_sensitive() and not w.active_transfer:
                yield 175
                return
            yield 50
        raise AssertionError('Firefox profile load timeout')
    ok(w.get_title()=='Iseul','window name')
    ok(w.get_icon_name()=='iseul' and Gtk.IconTheme.get_for_display(w.get_display()).has_icon('iseul'),'GTK icon resolved')
    w.nav.emit('row-activated',w.nav_items['firefox'])
    yield 340
    yield from settled()
    f=w.firefox
    ok(not f.profile.get_visible() and not f.buttons.get_visible(),'no fabricated or automatic profile')
    yield from d.mark(w,'firefox-empty')
    p=base/'a.default-release'
    p.mkdir(parents=True)
    q=base/'other'
    q.mkdir()
    (p/'prefs.js').write_text('// lab file\n')
    (q/'prefs.js').write_text('// secondary\n')
    (p/'chrome').mkdir()
    css=p/'chrome/userChrome.css'
    css.write_text('/* preserved local chrome */\n')
    user=p/'user.js'
    user.write_text('user_pref("lab.original", true);\n')
    initial=user.read_bytes(),css.read_bytes()
    (base/'profiles.ini').write_text('[Profile0]\nName=Personal <test>\nIsRelative=1\nPath=a.default-release\n'
                                    '[Profile1]\nName=Other\nIsRelative=1\nPath=other\n')
    click(f.refresh)
    yield from settled()
    ok(f.offset==1 and not f.selected and not f.buttons.get_visible(),'explicit choice with two profiles')
    f.profile.set_selected(1)
    yield 250
    ok(f.selected['path']==str(p) and f.apply.is_sensitive() and not f.remove.get_visible(),'selected only one new profile')
    f.mode.set_selected(2)
    yield 75
    if os.environ.get('DWN_BLUR')=='1':
        # This process uses the lab's private settings backend and extension copy.
        b=f.blur
        ok(b is not None,'private BMS schema')
        b.set_boolean('blur',True)
        b.set_boolean('enable-all',False)
        b.set_boolean('static-blur',True)
        b.set_strv('whitelist',['firefox','firefox_firefox'])
        yield 180
        ok(f.backdrop.get_visible() and b.get_boolean('static-blur'),'opening preserves static blur')
        yield from d.mark(w,'firefox-backdrop')
        def review(answer,change=False):
            click(f.toggle_blur)
            yield 240
            dlg=w.get_visible_dialog()
            ok(dlg is not None,'review shared blur setting')
            if change:b.set_strv('whitelist',['firefox','other'])
            dlg.emit('response',answer)
            dlg.close()
            yield 340
        yield from review('cancel')
        ok(b.get_boolean('static-blur'),'cancel keeps wallpaper')
        yield from review('yes',True)
        ok(not f.backdrop.get_visible() and b.get_boolean('static-blur'),'other application protected')
        b.set_strv('whitelist',['firefox'])
        b.set_boolean('enable-all',True)
        yield 100
        ok(not f.backdrop.get_visible(),'global blur cannot be changed')
        b.set_boolean('enable-all',False)
        yield 140
        yield from review('yes')
        ok(not b.get_boolean('static-blur'),'behind-window mode')
        yield from review('yes')
        ok(b.get_boolean('static-blur') and (user.read_bytes(),css.read_bytes())==initial,'wallpaper restored without profile writes')
    yield from d.mark(w,'firefox-review')
    click(f.apply)
    yield 220
    dialog=w.get_visible_dialog()
    ok(dialog and dialog.get_extra_child().get_text()==str(p),'confirmation shows full path')
    yield from d.mark(w,'firefox-consent')
    dialog.close()
    yield 350
    ok((user.read_bytes(),css.read_bytes())==initial and not (p/'.aurora-firefox').exists(),'cancel preserves files')
    with (p/'.parentlock').open('wb') as fp:
        fcntl.lockf(fp,fcntl.LOCK_EX)
        click(f.refresh)
        yield from settled()
        ok(f.selected.get('issue')=='busy' and not f.apply.is_sensitive(),'locked profile protected')
        yield from d.mark(w,'firefox-busy')
    click(f.refresh)
    yield from settled()
    def commit(button):
        click(button)
        yield 250
        dlg=w.get_visible_dialog()
        ok(dlg is not None,'review opened')
        dlg.emit('response','yes')
        dlg.close()
        yield from settled()
        yield 250
    user.write_bytes(initial[0]+b'// modified during review\n')
    yield from commit(f.apply)
    ok(not (p/'.aurora-firefox').exists() and f.selected['mode']=='none','concurrent edit blocked')
    for i in (2,1,0,2):
        name=('opaque','alpha','glass')[i]
        f.mode.set_selected(i)
        yield 130
        ok(f.frame.has_css_class(name) and f.apply.is_sensitive(),'preview '+name)
        yield from commit(f.apply)
        ok(f.selected.get('mode')==name and not f.apply.is_sensitive() and f.remove.is_sensitive(),'applied '+name)
        ok(not w.draft.edits and not w.get_visible_dialog(),'desktop settings clean')
        if not any(tag=='firefox-'+name for tag,_ in d.record['steps']):
            yield from d.mark(w,'firefox-'+name)
    # Use only the disposable extension copy. The GTK page must agree with
    # the installer even if neither the packaged version nor the mode changes.
    from firefox_page import BRIDGE
    theme=Path(BRIDGE).resolve().parent/'theme'
    assert (lab/'data').resolve() in theme.parents
    icon=theme/'icons/close.svg'
    original=icon.read_bytes()
    for data in [original+b'\n',original]:
        icon.write_bytes(data)
        click(f.refresh)
        yield from settled()
        ok(f.selected['mode']=='glass' and not f.selected['current'] and
           f.apply.is_sensitive(),'same mode update offered')
        if data!=original:
            yield from d.mark(w,'firefox-upgrade')
        yield from commit(f.apply)
        ok((p/'chrome/aurora/icons/close.svg').read_bytes()==data and
           f.selected['current'] and not f.apply.is_sensitive(),'byte update then no redundant install')
    # Only the separate helper exits abruptly, after the first atomic swap.
    # Navigation and a cancelled recovery must leave its journal untouched.
    assert p==lab/'user/.mozilla/firefox/a.default-release' and p.is_dir()
    before=(user.read_bytes(),css.read_bytes())
    simulate=subprocess.run(['/usr/bin/python3','-I','-B','-c',"""
import os,sys
from pathlib import Path
lab=Path(os.environ['DWN_LAB'])
engine=Path(sys.argv[1]).resolve().parent
p=Path(sys.argv[2]).resolve()
assert Path.home()==lab/'user' and lab/'data' in engine.parents
assert p==lab/'user/.mozilla/firefox/a.default-release'
sys.path.insert(0,str(engine))
from tools import install, recovery
move=recovery._move
def interrupt(src,dst,exchange=False):
    move(src,dst,exchange)
    if exchange and src==p/'chrome':
        os._exit(76)
recovery._move=interrupt
install.install(p,True,True)
""",BRIDGE,str(p)],timeout=10)
    marker=p/'.aurora-firefox/operation.json'
    ok(simulate.returncode==76 and marker.is_file(),'interrupted after exchange')
    click(f.refresh)
    yield from settled()
    ok(f.selected['mode']=='recover' and not f.mode.is_sensitive()
       and f.apply.is_sensitive() and not f.remove.get_visible(),'recovery only after interruption')
    click(f.apply)
    yield 300
    dialog=w.get_visible_dialog()
    ok(dialog and dialog.get_extra_child().get_text()==str(p),'recovery confirmation identifies profile')
    yield from d.mark(w,'firefox-recovery')
    dialog.close()
    yield 350
    ok(marker.is_file(),'cancel leaves recovery pending')
    # The profile registry can disappear while the page offers recovery.
    registry=base/'profiles.ini'
    hidden=base/'lab-profiles.hidden'
    registry.rename(hidden)
    try:
        click(f.refresh)
        yield from settled()
        ok(not f.buttons.get_visible() and f.mode.is_sensitive() and not f.selected,
           'empty refresh clears recovery-only state')
    finally:
        hidden.rename(registry)
    click(f.refresh)
    yield from settled()
    f.profile.set_selected(1)
    yield 200
    ok(f.selected['mode']=='recover' and not f.mode.is_sensitive(),'reselect recovery after empty refresh')
    yield from commit(f.apply)
    ok(f.selected['mode']=='glass' and f.selected['current'] and f.mode.is_sensitive() and
       not marker.exists() and (user.read_bytes(),css.read_bytes())==before,'recovered the reviewed state')
    for _ in range(6):
        w.navigate('home')
        w.navigate('firefox')
        yield 22
    yield from settled()
    f=w.firefox
    f.profile.set_selected(1)
    yield 210
    ok(f.selected['mode']=='glass','settings retained after rapid navigation')
    yield from commit(f.remove)
    ok(f.selected['mode']=='none' and f.apply.is_sensitive() and not f.remove.get_visible(),'restored state detected')
    ok(user.read_bytes()==initial[0]+b'// modified during review\n' and css.read_bytes()==initial[1],'exact originals restored')
    ok([file.name for file in q.iterdir()]==['prefs.js'],'other profile untouched')
    w.set_default_size(510,620)
    yield 620
    yield from settled()
    f=w.firefox
    f.profile.set_selected(1)
    yield 230
    ok(f.buttons.get_mapped() and f.buttons.get_width()<=w.get_width(),'narrow layout')
    yield from d.mark(w,'firefox-narrow')
    w.close()

