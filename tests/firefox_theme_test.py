#!/usr/bin/python3
"""Only synthetic profiles in a disposable home. Exercise the actual packaged bridge."""
from pathlib import Path
import fcntl
import json
import os
import subprocess
import tempfile
import unittest

ROOT=Path(__file__).resolve().parents[1]
BRIDGE=ROOT/'build/desktop-widgets-next@local/platform/firefox/bridge.py'
CLASSIC=b'/* keep original */\n:root {--my-local-property: 1;}\n'
PREF=b'user_pref("example",true);'
BASE=b'user_pref("example",false);\n'

class Profiles(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.home=Path(t.name)
        self.p=self.make('snap/firefox/common/.mozilla/firefox')
        self.c=self.p/'chrome'
        self.u=self.p/'user.js'
        self.u.write_bytes(PREF)
        self.d=self.p/'.aurora-firefox'
        self.parent=self.p/'.parentlock'
        self.parent.touch()

    def make(self,where):
        root=self.home/where
        p=root/'test.default'
        p.mkdir(parents=True)
        (root/'profiles.ini').write_text('[Profile0]\nName=테스트\nPath=test.default\nIsRelative=1\n')
        (p/'prefs.js').write_bytes(BASE)
        return p

    def run_api(self,payload=None):
        args=['/usr/bin/python3','-B',BRIDGE]+(['--commit'] if payload is not None else [])
        call=subprocess.run(args,env={'HOME':str(self.home),'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'},
                            text=True,input=json.dumps(payload) if payload is not None else None,
                            capture_output=True,check=True,timeout=10)
        self.assertEqual(call.stderr,'')
        return json.loads(call.stdout)

    def get(self):
        info=self.run_api()
        self.assertEqual(info['skipped'],0)
        self.assertEqual(len(info['profiles']),1)
        return info['profiles'][0]

    def put(self,mode,info=None):
        info=info or self.get()
        return self.run_api(dict(mode=mode,path=info['path'],stamp=info['stamp']))

    def change(self,mode):
        self.assertEqual(self.put(mode),{'status':'changed'})

    def tearDown(self):
        self.assertEqual((self.p/'prefs.js').read_bytes(),BASE)
        self.assertFalse((self.d/'prefs.js.snapshot').exists())

    def test_detection_is_read_only(self):
        self.parent.unlink()
        files=list(self.p.rglob('*'))
        info=self.get()
        self.assertEqual(info['mode'],'none')
        self.assertEqual(info['kind'],'Snap')
        self.assertEqual(files,list(self.p.rglob('*')))
        self.assertEqual(self.u.read_bytes(),PREF)

    def test_discovery(self):
        for root in ['.mozilla/firefox','.config/mozilla/firefox',
                     '.var/app/org.mozilla.firefox/.mozilla/firefox']:
            self.make(root)
        out=self.run_api()
        self.assertEqual(len(out['profiles']),4)
        self.assertCountEqual([x['kind'] for x in out['profiles']],['Firefox','Firefox','Snap','Flatpak'])
        (self.p.parent/'profiles.ini').write_text('[Profile0]\nPath=../outside\n')
        self.assertEqual(self.run_api()['skipped'],1)

    def test_migrate_existing_and_restore(self):
        self.c.mkdir()
        (self.c/'userChrome.css').write_bytes(CLASSIC)
        (self.c/'userContent.css').write_text('/* browser */')
        self.change('glass')
        state=json.loads((self.d/'state.json').read_bytes())
        state['version']='0.2.0'
        state.pop('original_chrome')
        (self.d/'state.json').write_text(json.dumps(state))
        self.assertEqual(self.get()['version'],'0.2.0')
        self.assertEqual(self.get()['mode'],'glass')
        self.change('opaque')
        self.assertNotIn('glass.css',(self.c/'userChrome.css').read_text())
        self.change('alpha')
        self.assertIn('transparency.css',(self.c/'userChrome.css').read_text())
        self.change('glass')
        self.assertEqual(self.put('glass'),{'status':'unchanged'})
        self.assertIn('glass.css',(self.c/'userChrome.css').read_text())
        self.assertEqual(self.u.read_bytes().count(b'BEGIN AURORA'),1)
        self.assertEqual((self.c/'userContent.css').read_text(),'/* browser */')
        self.change('remove')
        self.assertEqual((self.c/'userChrome.css').read_bytes(),CLASSIC)
        self.assertFalse(self.c.is_symlink())
        self.assertEqual(self.u.read_bytes(),PREF)

    def test_empty_profile(self):
        self.u.unlink()
        self.parent.unlink()
        self.assertEqual(self.get()['mode'],'none')
        self.assertFalse(self.parent.exists())
        self.change('glass')
        # Keep the lock inode across writes so an already-open browser fd
        # cannot become detached from the protected path after release.
        self.assertEqual(self.parent.read_bytes(),b'')
        self.assertEqual(self.parent.stat().st_mode & 0o777,0o600)
        identity=self.parent.stat().st_ino
        self.change('remove')
        self.assertEqual(self.parent.stat().st_ino,identity)
        with self.parent.open('r+') as f:
            fcntl.lockf(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
        self.assertFalse(self.c.exists())
        self.assertFalse(self.u.exists())
        self.assertEqual(self.get()['mode'],'none')

    def test_symlink_to_theme_restored(self):
        t=self.p.parent/'old'
        t.mkdir()
        (t/'userChrome.css').write_bytes(CLASSIC)
        for path in ('../old',str(t)):
            self.c.symlink_to(path)
            self.change('opaque')
            self.assertIn('original-chrome/userChrome.css',(self.c/'userChrome.css').read_text())
            self.change('remove')
            self.assertEqual(os.readlink(self.c),path)
            self.c.unlink()
            self.assertEqual((t/'userChrome.css').read_bytes(),CLASSIC)

    def test_lock_and_stale_profile(self):
        first=self.get()
        with self.parent.open('r+') as f:
            fcntl.lockf(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            self.assertEqual(self.get()['issue'],'busy')
            self.assertEqual(self.put('glass',first)['issue'],'busy')
        (self.p/'lock').symlink_to('127.0.0.1:456')
        self.assertEqual(self.put('glass',first)['issue'],'busy')
        (self.p/'lock').unlink()
        self.u.write_bytes(b'/* new settings */')
        self.assertEqual(self.put('glass',first)['issue'],'stale')
        self.assertFalse(self.d.exists())
        self.assertFalse(self.c.exists())

    def test_modern_lock_without_process(self):
        link=self.p/'lock'
        first=self.get()
        link.symlink_to('127.0.0.1:+456')
        with self.parent.open('r+') as f:
            fcntl.lockf(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            self.assertEqual(self.get()['issue'],'busy')
            self.assertEqual(self.put('glass',first)['issue'],'busy')
        self.assertEqual(self.put('glass',first)['status'],'changed')
        self.assertEqual(os.readlink(link),'127.0.0.1:+456')
        self.parent.unlink()
        self.assertEqual(self.get()['issue'],'busy')
        self.assertFalse(self.parent.exists())

    def test_unlisted_and_links(self):
        info=self.get()
        info['path']=str(self.home)
        self.assertEqual(self.put('glass',info)['issue'],'stale')
        self.u.unlink()
        self.u.symlink_to('prefs.js')
        self.assertIn('issue',self.get())
        self.assertFalse(self.d.exists())

    def test_conflict_and_journal(self):
        self.change('alpha')
        previous=self.get()
        mark=self.d/'operation.json'
        mark.write_text('{}')
        self.assertEqual(self.get()['issue'],'interrupted')
        self.assertEqual(self.put('remove',previous)['issue'],'interrupted')
        mark.unlink()
        file=self.c/'aurora/modules/top.css'
        file.write_bytes(CLASSIC)
        self.assertEqual(self.put('remove',previous)['issue'],'conflict')
        self.assertEqual(file.read_bytes(),CLASSIC)
        self.assertIn(b'BEGIN AURORA',self.u.read_bytes())

    def test_unrelated_user_js_edits_survive(self):
        self.change('glass')
        self.u.write_bytes(self.u.read_bytes()+b'// new user pref\n')
        self.change('remove')
        self.assertEqual(self.u.read_bytes(),PREF+b'\n// new user pref\n')

    def test_block_changed(self):
        self.change('opaque')
        self.u.write_bytes(PREF)
        self.assertEqual(self.get()['issue'],'conflict')
        self.assertTrue(self.d.exists())

if __name__=='__main__':unittest.main(verbosity=2)
