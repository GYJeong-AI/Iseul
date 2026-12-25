"""Drive only the test guest's installed copy, with the guest's lab profile."""
import json, os, sys, subprocess
import fcntl,time
from pathlib import Path

lab=Path(os.environ['DWN_LAB'])
home=lab/'user'
p=home/'lab-profile'
assert home==Path.home() and os.getenv('DWN_PRIVATE_DAEMON') and os.getenv('LIBGL_ALWAYS_SOFTWARE')=='1'
assert Path('/usr/bin/firefox-esr').exists() and lab/'data'==Path(os.environ['XDG_DATA_HOME'])
assert Path('/tmp/dwn-source/tests/firefox_change.py').samefile(__file__)
bridge=lab/'data/gnome-shell/extensions/desktop-widgets-next@local/platform/firefox/bridge.py'
def request(payload=None):
    argv=['/usr/bin/python3','-B',str(bridge)]
    if payload:argv.append('--commit')
    return json.loads(subprocess.run(argv,input=json.dumps(payload),capture_output=True,text=True,check=True).stdout)

def read():
    result=request()
    item=next(x for x in result['profiles'] if x['path']==str(p))
    print('Theme',item.get('version'),item.get('mode'),item.get('issue'),flush=True)
    return item
def reload_probe(step):
    """Same-size edits only on a disposable copy alongside the lab profile."""
    import shutil
    global bridge
    root=bridge.parent
    if step!='test-return':
        copy=home/step
        assert copy.parent==home and not copy.exists()
        shutil.copytree(root,copy)
        bridge=copy/'bridge.py'
        edits=[('modules/colors.css',b'#ff6058',b'#7744ee')]
        if step=='test-svg':
            edits.append(('icons/close.svg',b'#242429',b'#ffffff'))
        for name,old,new in edits:
            f=copy/'theme'/name
            st=f.stat()
            data=f.read_bytes()
            assert len(old)==len(new) and data.count(old)==1
            f.write_bytes(data.replace(old,new))
            os.utime(f,ns=(st.st_atime_ns,st.st_mtime_ns))
    item=read()
    assert item['mode']=='glass' and not item['current'] and item['can_apply']
    def switch(previous):
        return request(dict(mode='glass',path=str(p),stamp=previous['stamp']))
    assert switch(item)==dict(status='changed')
    current=read()
    assert current['version']==item['version'] and current['mode']=='glass' and current['current']
    st=(p/'chrome').stat()
    assert switch(current)==dict(status='unchanged')
    assert os.path.samestat(st,(p/'chrome').stat())
    for name in ('modules/colors.css','icons/close.svg'):
        assert (p/'chrome/aurora'/name).read_bytes()==(bridge.parent/'theme'/name).read_bytes()


# Synthetic user files are created only in a fresh, private home above.
# The custom style targets the browser menu button, never web content.
upwards=os.environ.get('DWN_DEW_PLAN')=='custom' and os.environ.get('DWN_DETAIL')=='1'
linked=os.environ.get('DWN_DEW_PLAN')=='custom' and os.environ.get('DWN_DEW_RUN') in ('2','3')
chain=linked and os.environ['DWN_DEW_RUN']=='3'
assert not (upwards and linked)
imported=(b'@import url("../marker.css");\n' if upwards else b'@import url("styles/marker.css");\n')
if chain:imported=b'@import url("indirect.css");\n'
untouched=b'/* userContent file left as supplied */\n'
indicator=b'#PanelUI-menu-button { box-shadow: inset 0 0 0 4px #e20ade !important; }\n'
new_indicator=indicator.replace(b'#e20ade',b'#0ad3c8')
later=b'// Test changes after first install\nuser_pref("iseul.lab.keep", 7);\n'


def custom(step):
    assert p.is_dir() and not p.is_symlink()
    c=p/'chrome'
    marker=(p/'marker.css' if upwards else p/'assets/marker.css' if linked else c/'styles/marker.css')
    identity=lab/'custom-chrome-inode'
    if step=='custom-begin':
        assert not os.path.lexists(c) and not identity.exists()
        if linked:
            c.mkdir()
            (p/'assets').mkdir()
            (c/'styles').symlink_to('../assets')
            if chain:(c/'indirect.css').symlink_to('styles/marker.css')
        else:
            (c/'styles').mkdir(parents=True)
        identity.write_text(str(c.stat().st_ino))
        (c/'userChrome.css').write_bytes(imported)
        (c/'userContent.css').write_bytes(untouched)
        marker.write_bytes(indicator)
        with (p/'user.js').open('ab') as fs:
            fs.write(b'user_pref("toolkit.legacyUserProfileCustomizations.stylesheets", true);\n')
        assert read()['custom']
    elif step=='custom-edit':
        assert read()['mode']=='glass'
        assert (c/'styles').is_symlink() and marker.read_bytes()==indicator
        backup=p/'.aurora-firefox/original-user.js'
        assert backup.read_bytes()==(lab/'userjs.initial').read_bytes()
        marker.write_bytes(new_indicator)
        with (p/'user.js').open('ab') as fs:fs.write(later)
    else:
        assert step=='remove'
        assert (p/'user.js').read_bytes()==(lab/'userjs.initial').read_bytes()+later
        assert int(identity.read_text())==c.stat().st_ino
        if linked:
            assert os.readlink(c/'styles')=='../assets' and marker.samefile(c/'styles/marker.css')
            if chain:assert marker.samefile(c/'indirect.css')
            print('PASS preserved custom sibling symlink')
        else:
            assert not (c/'styles').is_symlink()
        assert (c/'userChrome.css').read_bytes()==imported
        assert (c/'userContent.css').read_bytes()==untouched
        assert marker.read_bytes()==new_indicator
        assert not (p/'.aurora-firefox').exists()
        print('PASS restored chrome inode, CSS import, content sheet and subsequent edits')
    return


def check():
    item=read()
    mode=sys.argv[1]
    if mode=='busy':
        assert item.get('issue')=='busy',item
        return
    if item.get('issue')=='busy':
        for _ in range(10):
            print('lock', (p/'lock').is_symlink(), (p/'parent.lock').is_file(), (p/'.parentlock').exists())
            if (p/'.parentlock').exists():
                try:
                    with (p/'.parentlock').open() as f:
                        fcntl.lockf(f,fcntl.LOCK_SH|fcntl.LOCK_NB)
                        print('ESR fcntl lock free')
                except BlockingIOError:
                    print('ESR fcntl still held')
            time.sleep(.3)
            item=read()
            if not item.get('issue'):break
    assert not item.get('issue'),item
    if mode in ('custom-begin','custom-edit'):
        custom(mode)
        return
    if mode in ('test-css','test-svg','test-return'):
        reload_probe(mode)
        return
    if mode=='original':
        assert item['mode']=='none'
        (lab/'userjs.initial').write_bytes((p/'user.js').read_bytes())
        return
    assert mode in ('opaque','alpha','glass','remove')
    result=request(dict(mode=mode,path=str(p),stamp=item['stamp']))
    assert result.get('status')=='changed',result
    assert read()['mode']==('none' if mode=='remove' else mode)
    if mode=='remove':
        if (lab/'custom-chrome-inode').exists():
            custom(mode)
            return
        assert (lab/'userjs.initial').read_bytes()==(p/'user.js').read_bytes()
        assert not (p/'chrome').exists()
if __name__=='__main__':check()

