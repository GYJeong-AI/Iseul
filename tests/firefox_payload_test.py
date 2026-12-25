"""Exercise packaged Iseul and altered copies, never the account profile."""
import hashlib
import json
import os
import shutil
import unittest
import firefox_theme_test as baseline


def identity(root):
    return {str(p.relative_to(root)): (p.lstat().st_ino, p.lstat().st_mtime_ns,
            os.readlink(p) if p.is_symlink() else
            hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else '')
            for p in root.rglob('*')}


class Content(unittest.TestCase):
    def setUp(self):
        self.case=baseline.Profiles('test_empty_profile')
        self.case.setUp()
        self.addCleanup(self.case.doCleanups)
        folder=self.case.home/'engine'
        shutil.copytree(baseline.BRIDGE.parent,folder)
        self.addCleanup(setattr,baseline,'BRIDGE',baseline.BRIDGE)
        baseline.BRIDGE=folder/'bridge.py'
        self.theme=folder/'theme'
        self.case.c.mkdir()
        (self.case.c/'userChrome.css').write_bytes(b'/* personal */')
        self.case.change('glass')
        self.assertTrue(self.case.get()['current'])

    def tearDown(self):
        self.case.tearDown()

    def test_same_version_file_changes_and_repeat(self):
        c=self.case
        original=(c.d/'original-chrome/userChrome.css').read_bytes()
        for rel in ('modules/glass.css','icons/close.svg','modules/colors.css','userChrome.css'):
            src=self.theme/rel
            mtime=src.stat().st_mtime_ns
            data=src.read_bytes().replace(b' ',b'\t',1)
            self.assertNotEqual(data,src.read_bytes())
            self.assertEqual(len(data),src.stat().st_size)
            src.write_bytes(data)
            os.utime(src,ns=(mtime,mtime))
            self.assertFalse(c.get()['current'])
            c.change('glass')
            self.assertEqual((c.c/'aurora'/rel).read_bytes(),data)
            self.assertTrue(c.get()['current'])
            before=identity(c.p)
            self.assertEqual(c.put('glass'),{'status':'unchanged'})
            self.assertEqual(before,identity(c.p))
        c.change('remove')
        self.assertEqual((c.c/'userChrome.css').read_bytes(),original)
        self.assertEqual(c.u.read_bytes(),baseline.PREF)

    def test_added_removed_assets(self):
        c=self.case
        css=self.theme/'modules/extra.css'
        css.write_text('/* new */')
        self.assertFalse(c.get()['current'])
        c.change('glass')
        self.assertTrue((c.c/'aurora/modules/extra.css').exists())
        css.unlink()
        self.assertFalse(c.get()['current'])
        c.change('glass')
        self.assertFalse((c.c/'aurora/modules/extra.css').exists())
        self.assertTrue(c.get()['current'])

    def test_changed_between_preview_and_commit(self):
        c=self.case
        before=identity(c.p)
        info=c.get()
        with (self.theme/'icons/restore.svg').open('ab') as f:
            f.write(b'\n')
        self.assertEqual(c.put('alpha',info),{'issue':'stale'})
        self.assertEqual(before,identity(c.p))
        c.change('alpha')
        self.assertTrue(c.get()['current'])

    def test_broken_package_preserves_restore(self):
        c=self.case
        for rel in ['icons/close.svg','modules/top.css']:
            (self.theme/rel).unlink()
        self.assertFalse(c.get()['can_apply'])
        self.assertEqual(c.put('glass'),{'issue':'package'})
        c.change('remove')
        self.assertEqual((c.c/'userChrome.css').read_bytes(),b'/* personal */')

    def test_new_distribution_does_not_cover_user_edit(self):
        c=self.case
        info=c.get()
        (self.theme/'modules/top.css').write_bytes(b'/* new */')
        installed=c.c/'aurora/modules/top.css'
        installed.write_bytes(b'/* custom edit */')
        self.assertEqual(c.get()['issue'],'conflict')
        self.assertEqual(c.put('glass',info)['issue'],'conflict')
        self.assertEqual(installed.read_bytes(),b'/* custom edit */')

    def test_supported_old_version_same_payload(self):
        c=self.case
        path=c.d/'state.json'
        state=json.loads(path.read_bytes())
        state['version']='0.2.0'
        path.write_text(json.dumps(state))
        self.assertTrue(c.get()['current'])
        before=identity(c.p)
        self.assertEqual(c.put('glass')['status'],'unchanged')
        self.assertEqual(identity(c.p),before)

    def test_generated_wrapper_changed(self):
        c=self.case
        state=c.d/'state.json'
        old=json.loads(state.read_bytes())
        wrapper=c.c/'userChrome.css'
        wrapper.write_bytes(wrapper.read_bytes()+b'\n')
        old['hashes']['userChrome.css']=hashlib.sha256(wrapper.read_bytes()).hexdigest()
        state.write_text(json.dumps(old))
        self.assertFalse(c.get()['current'])
        c.change('glass')
        self.assertTrue(c.get()['current'])

    def test_local_changes_survive_update_and_removal(self):
        c=self.case
        backup=c.d/'original-user.js'
        self.assertEqual(backup.read_bytes(),baseline.PREF)
        c.u.write_bytes(c.u.read_bytes()+b'// new choice\n')
        local=c.d/'original-chrome/userChrome.css'
        local.write_bytes(b'/* local edit */')
        (self.theme/'modules/buttons.css').write_bytes(b'/* distribution fix */')
        c.change('glass')
        self.assertEqual(backup.read_bytes(),baseline.PREF)
        self.assertEqual(local.read_bytes(),b'/* local edit */')
        c.change('remove')
        self.assertEqual(c.u.read_bytes(),baseline.PREF+b'\n// new choice\n')
        self.assertEqual((c.c/'userChrome.css').read_bytes(),b'/* local edit */')

    def test_broken_or_linked_package_cannot_overwrite(self):
        c=self.case
        extra=self.theme/'icons/extra.svg'
        extra.symlink_to(c.u)
        self.assertFalse(c.get()['can_apply'])
        before=identity(c.p)
        self.assertEqual(c.put('opaque'),{'issue':'package'})
        self.assertEqual(identity(c.p),before)
        c.change('remove')


if __name__=='__main__':
    unittest.main(verbosity=2)
