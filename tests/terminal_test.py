#!/usr/bin/python3
import json,os,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]/"build/desktop-widgets-next@local"
sys.path.insert(0,str(ROOT/"platform/terminal"))
sandbox=tempfile.TemporaryDirectory(prefix="next-term-tests-")
for key in ("HOME","XDG_CONFIG_HOME","XDG_DATA_HOME","XDG_CACHE_HOME","XDG_RUNTIME_DIR"):
    path=Path(sandbox.name)/key
    path.mkdir(mode=0o700)
    os.environ[key]=str(path)
os.environ["GSETTINGS_BACKEND"]="memory"
from profiles import Profiles,settings
from material import Asset,Material,BEGIN,LIMIT
ID="a"*32

class MaterialTests(unittest.TestCase):
    def setUp(self):
        self.local=tempfile.TemporaryDirectory(dir=sandbox.name)
        self.addCleanup(self.local.cleanup)
        self.root=Path(self.local.name)
        self.manager=Profiles(settings(),True)
        self.manager.material=self.mat=Material()
        self.mat.user=self.root/"gtk.css"
        self.mat.palette=self.root/"next.palette"
        self.css=self.mat.user
        self.palette=self.mat.palette
        if self.manager.list:
            self.manager.source.reset(self.manager.key)
            self.manager.list.set_strv("profile-uuids",[ID])
            self.manager.list.set_string("default-profile-uuid",ID)
            self.manager.list.set_string("interface-style","light")
            self.profile=self.manager.profile(ID)
            self.profile.set_string("palette","gnome")
            self.profile.set_double("opacity",.94)

    def test_preexisting_files(self):
        self.palette.write_bytes(b"not ours")
        with self.assertRaises(ValueError): self.mat.plan({},True,.7)
        self.assertFalse(self.css.exists())
        self.assertEqual(self.palette.read_bytes(),b"not ours")
        self.palette.unlink()
        self.css.write_bytes(BEGIN)
        with self.assertRaises(ValueError): self.mat.plan({},True,.7)

    def test_unsafe(self):
        self.palette.write_bytes(b"do not change")
        self.css.symlink_to(self.palette)
        with self.assertRaises(ValueError): Asset.read(self.css)
        self.css.unlink()
        os.link(self.palette,self.css)
        with self.assertRaises(ValueError): Asset.read(self.css)
        self.css.unlink()
        for contents in (b"test\0",b"\xff",b"x"*(LIMIT+1)):
            self.css.write_bytes(contents)
            with self.assertRaises(ValueError): Asset.read(self.css)
        self.assertEqual(self.palette.read_bytes(),b"do not change")

    def test_concurrent(self):
        self.css.write_bytes(b"original")
        record,writes=self.mat.plan({},False,1)
        self.css.write_bytes(b"changed")
        with self.assertRaises(ValueError): writes[0][0].put(writes[0][1])
        self.mat.remove(record)
        self.assertEqual(self.css.read_bytes(),b"changed")
        self.assertFalse(self.palette.exists())

    def test_external_changes(self):
        self.css.write_bytes("/* UTF-8 그대로 */\r\n".encode())
        record,writes=self.mat.plan({},False,1)
        for asset,value in writes: asset.put(value)
        self.palette.write_bytes(b"external")
        self.css.write_bytes(self.css.read_bytes().replace(b"34px",b"45px"))
        before=self.css.read_bytes()
        with self.assertRaises(ValueError): self.mat.plan(record,True,.4)
        self.mat.remove(record)
        self.assertEqual(self.css.read_bytes(),before)
        self.assertEqual(self.palette.read_bytes(),b"external")

    def test_empty_original_file(self):
        self.css.touch()
        record,writes=self.mat.plan({},False,1)
        for asset,value in writes: asset.put(value)
        self.mat.remove(record)
        self.assertEqual(self.css.read_bytes(),b"")
        self.assertFalse(self.palette.exists())

    def test_interrupt_in_middle_of_sync(self):
        if not self.manager.list: self.skipTest("Ptyxis schema missing")
        self.css.write_bytes(b"/* original */\n")
        method=Asset.put
        def interrupt(asset,value):
            if asset.path==self.palette: raise OSError("test pause")
            method(asset,value)
        with patch.object(Asset,"put",interrupt):
            with self.assertRaises(OSError): self.manager.sync(True)
        self.assertIn(BEGIN,self.css.read_bytes())
        self.assertTrue(json.loads(self.manager.source.get_string(self.manager.key))["files"]["pending"])
        lost=Profiles(settings(),True)
        lost.material=self.mat
        lost.sync(False)
        self.assertEqual(self.css.read_bytes(),b"/* original */\n")
        self.assertFalse(self.palette.exists())
        self.assertEqual(self.profile.get_string("palette"),"gnome")
        self.assertEqual(lost.source.get_string(lost.key),"{}")

    def test_recover_after_restart(self):
        if not self.manager.list: self.skipTest("Ptyxis schema missing")
        self.manager.sync(True)
        self.manager.source.set_int("terminal-header-transparency",15)
        self.manager.sync(True)
        self.assertEqual(self.css.read_bytes().count(BEGIN),1)
        self.assertFalse(b"@import" in self.css.read_bytes())
        self.assertEqual(self.manager.list.get_string("interface-style"),"dark")
        self.profile.set_double("opacity",.59)
        resumed=Profiles(settings(),True)
        resumed.material=self.mat
        resumed.sync(True)
        resumed.sync(False)
        self.assertEqual(self.profile.get_string("palette"),"gnome")
        self.assertEqual(self.profile.get_double("opacity"),.59)
        self.assertEqual(self.manager.list.get_string("interface-style"),"light")
        self.assertFalse(self.css.exists() or self.palette.exists())

    def test_malformed_backup_refused(self):
        if not self.manager.list: self.skipTest("Ptyxis schema missing")
        for invalid in ("[]","{",'{"id":".."}','{"id":"'+ID+'","profile":{"uuid":1}}'):
            self.manager.source.set_string(self.manager.key,invalid)
            with self.assertRaises(ValueError): self.manager.sync(False)
            self.assertEqual(self.manager.source.get_string(self.manager.key),invalid)
            self.assertFalse(self.css.exists() or self.palette.exists())

if __name__=="__main__":unittest.main()
