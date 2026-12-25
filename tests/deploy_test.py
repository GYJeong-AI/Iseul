#!/usr/bin/python3
from pathlib import Path
import hashlib,json,os,shutil,subprocess,sys,tempfile,unittest
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
sandbox=tempfile.TemporaryDirectory(prefix="dwn-deploy-")
os.environ.pop('DBUS_SESSION_BUS_ADDRESS',None)
os.environ.update(HOME=sandbox.name,GSETTINGS_BACKEND='memory',XDG_DATA_HOME=sandbox.name+'/data',
                  XDG_CONFIG_HOME=sandbox.name+'/config',XDG_STATE_HOME=sandbox.name+'/state')
import manage
from gi.repository import Gio

class TestDeployment(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(dir=sandbox.name)
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name)
        self.m=manage.Deployer(self.path/'설치 자료')
        self.legacy=self.m.target.with_name('desktop-widgets@local')/'extension.js'
        self.legacy.parent.mkdir(parents=True)
        self.legacy.write_bytes(b'untouched')
        self.data=self.m.data/'desktop-widgets-next/tasks.json'
        self.data.parent.mkdir(parents=True)
        self.data.write_bytes(b"user tasks")
        self.shell=Gio.Settings.new('org.gnome.shell')
        self.shell.set_strv('enabled-extensions',['desktop-widgets@local'])

    def tearDown(self):
        self.assertEqual(self.data.read_bytes(),b"user tasks")
        self.assertEqual(self.legacy.read_bytes(),b"untouched")
        self.assertEqual(self.shell.get_strv('enabled-extensions'),['desktop-widgets@local'])

    def updated(self):
        stage=self.path/'mock-next-release'
        shutil.copytree(manage.DEFAULT,stage)
        file=stage/'metadata.json'
        meta=json.loads(file.read_bytes())
        meta['version']+=1
        file.write_text(json.dumps(meta))
        index=stage/'checksums.json'
        digest=json.loads(index.read_bytes())
        digest['metadata.json']=manage.sha(file)
        index.write_text(json.dumps(digest))
        return stage

    def test_install_update_rollback_remove_recover(self):
        m=self.m
        m.switch('install')
        self.assertEqual(m.current(),manage.verify(manage.DEFAULT))
        subprocess.run(['desktop-file-validate',m.entry],check=True)
        self.assertEqual(m.switch('install')['action'],'unchanged')
        release=self.updated()
        with self.assertRaises(ValueError): m.switch("install",release)
        saved=m.switch('update',release)
        self.assertEqual(m.current(),manage.verify(release))
        self.assertEqual(m.switch('rollback',release=saved['archived'])['current'],manage.verify(manage.DEFAULT))
        m.switch("remove")
        self.assertIsNone(m.current())
        self.assertFalse(m.entry.exists())
        self.assertEqual(m.switch('remove')['action'],'unchanged')
        self.assertEqual(m.switch('rollback')['current'],manage.verify(manage.DEFAULT))
        self.assertTrue(m.entry.is_file())

    @unittest.skipUnless(os.environ.get('DWN_VERIFY_PRIOR_BUILD'),'provide a verified prior build for upgrade')
    def test_real_predecessor(self):
        prior=Path(os.environ['DWN_VERIFY_PRIOR_BUILD']).resolve()
        before=manage.verify(prior)
        after=manage.verify(manage.DEFAULT)
        self.assertEqual(before['version'],after['version'])
        self.assertNotEqual(before['sha256'],after['sha256'])
        self.assertEqual(self.m.switch('install',prior)['current'],before)
        previous_entry=self.m.entry.read_bytes()
        self.assertIn(b'Name=Desktop Widgets Next\n',previous_entry)
        result=self.m.switch('update',manage.DEFAULT)
        self.assertEqual(self.m.current(),after)
        entry=self.m.entry.read_text()
        for language in ('','[ko]','[ja]'):
            self.assertIn('Name'+language+'=Iseul\n',entry)
        icon=Path(next(line[5:] for line in entry.splitlines() if line.startswith('Icon=')))
        self.assertEqual(manage.sha(icon),'d51909014f18b1b5a6fd879c324c77b44839bb5e2d31a5159689b712897f52ae')
        subprocess.run(['desktop-file-validate',self.m.entry],check=True)
        self.assertEqual(self.m.switch('rollback',release=result['archived'])['current'],before)
        self.assertEqual(self.m.entry.read_bytes(),previous_entry)
        self.assertEqual(self.m.current(),before)
        self.assertEqual(manage.verify(prior),before)
        self.assertEqual(self.m.switch('update',manage.DEFAULT)['current'],after)

    def test_interrupted_rename(self):
        m=self.m
        before=m.switch('install')['current']
        release=self.updated()
        archive='20261201T000000000000-1234567890ab'
        tx={'before':before['sha256'],'after':manage.verify(release)['sha256'],'archive':archive}
        m.journal.write_text(json.dumps(tx))
        m.target.rename(m.releases/archive)
        with self.assertRaises(ValueError): m.switch('install')
        self.assertEqual(m.switch('recover')['action'],'recovered')
        self.assertEqual(m.current(),before)
        self.assertFalse(m.journal.exists())

    def test_interrupted_commit(self):
        m=self.m
        before=m.switch('install')['current']
        release=self.updated()
        archive='20261201T000000000000-1234567890ab'
        tx={'before':before['sha256'],'after':manage.verify(release)['sha256'],'archive':archive}
        m.journal.write_text(json.dumps(tx))
        m.target.rename(m.releases/archive)
        release.rename(m.target)
        m.entry.unlink()
        self.assertEqual(m.switch('recover')['action'],'completed')
        self.assertTrue(m.entry.is_file())
        self.assertEqual(m.current()['version'],before['version']+1)
        self.assertEqual(m.current()['sha256'],tx['after'])

    def test_recovery_keeps_journal_if_previous_corrupted(self):
        m=self.m
        before=m.switch('install')['current']
        archive='20261201T000000000000-1234567890ab'
        tx={'before':before['sha256'],'after':None,'archive':archive}
        m.journal.write_text(json.dumps(tx))
        m.target.rename(m.releases/archive)
        path=m.releases/archive/'extension.js'
        original=path.read_bytes()
        path.write_bytes(b'changed')
        with self.assertRaises(ValueError): m.switch('recover')
        self.assertTrue(m.journal.exists())
        self.assertTrue(m.entry.exists())
        path.write_bytes(original)
        self.assertEqual(m.switch('recover')['action'],'completed')
        self.assertEqual(m.switch('rollback')['current'],before)

    def test_fault_during_copy(self):
        m=self.m
        prev=m.switch("install")["current"]
        updated=self.updated()
        with patch.object(manage.shutil,"copytree",side_effect=OSError("Disk full")):
            with self.assertRaises(OSError): m.switch("update",updated)
        self.assertEqual(m.current(),prev)
        self.assertFalse(m.journal.exists())

    def test_protect_modifications(self):
        m=self.m
        m.switch('install')
        settings=m.target/'extension.js'
        settings.write_bytes(b'user changes')
        for op in ['remove','install','update','recover']:
            with self.assertRaises(ValueError): m.switch(op)
        self.assertEqual(settings.read_bytes(),b'user changes')

    def test_protect_external_launcher(self):
        m=self.m
        m.entry.parent.mkdir()
        m.entry.write_bytes(b'other app')
        with self.assertRaises(ValueError): m.switch("install")
        self.assertEqual(m.entry.read_bytes(),b'other app')
        self.assertFalse(m.target.exists())

    def test_refuse_link_and_nonregular(self):
        m=self.m
        m.target.symlink_to(self.legacy.parent)
        with self.assertRaises(ValueError): m.switch('install')
        m.target.unlink()
        build=self.updated()
        (build/'escape').symlink_to(self.legacy)
        with self.assertRaises(ValueError): m.switch("install",build)
        (build/'escape').unlink()
        os.mkfifo(build/'fifo')
        with self.assertRaises(ValueError): m.switch('install',build)
        self.assertFalse(m.target.exists())

    def test_single_writer(self):
        with self.m.locked():
            with self.assertRaises(BlockingIOError): self.m.switch('install')

    def test_while_active(self):
        self.shell.set_strv('enabled-extensions',[manage.EXT])
        try:
            with self.assertRaises(ValueError): self.m.switch('install')
        finally: self.shell.set_strv('enabled-extensions',['desktop-widgets@local'])

if __name__=='__main__':unittest.main()
