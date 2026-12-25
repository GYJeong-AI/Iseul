#!/usr/bin/python3
import json, os, shlex, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from portable import LOCATIONS, DEFAULT, deploy, engine_path, sha

class TestMonitorPackages(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(prefix="dwn-adapters-")
        self.addCleanup(temp.cleanup)
        self.data=Path(temp.name)/"user's 모니터 $HOME 100%"
        self.data.mkdir()
        self.other=self.data/"old"
        self.other.write_bytes(b"untouched")
    def tearDown(self):
        self.assertEqual(self.other.read_bytes(),b"untouched")
    def test_complete_lifecycle(self):
        variant=self.data/"different"
        shutil.copytree(DEFAULT,variant)
        meta=variant/"metadata.json"
        info=json.loads(meta.read_bytes())
        info["version"]+=1
        meta.write_text(json.dumps(info))
        index=variant/"checksums.json"
        digest=json.loads(index.read_bytes())
        digest["metadata.json"]=sha(meta)
        index.write_text(json.dumps(digest))
        for key,where in LOCATIONS.items():
            with self.subTest(target=key):
                install=deploy(self.data,key,"install")
                first=install["installed"]
                self.assertEqual(first,deploy(self.data,key,"install")["installed"])
                program=self.data/where/engine_path(key)
                self.assertTrue(program.exists())
                if key=="xfce":self.assertEqual(shlex.split(install["command"]),[str(program),"--genmon"])
                label=subprocess.check_output([program,"--genmon" if key=="xfce" else "--panel"],text=True)
                self.assertRegex(label,r"CPU \d+%   RAM \d+%")
                new=deploy(self.data,key,"update",variant)
                self.assertNotEqual(new["installed"],first)
                self.assertEqual(new["previous"],first)
                self.assertEqual(deploy(self.data,key,"rollback",release=first)["installed"],first)
                self.assertEqual(deploy(self.data,key,"remove")["removed"],first)
                self.assertFalse(os.path.lexists(program))
                self.assertEqual(2,len(deploy(self.data,key,"status")["versions"]))
                self.assertEqual(deploy(self.data,key,"rollback",release=first)["installed"],first)
    def test_unknown_directories(self):
        for key,relative in LOCATIONS.items():
            where=self.data/relative
            where.mkdir(parents=True)
            (where/"user").write_bytes(b"owned")
            for op in ["install","remove","rollback","update"]:
                with self.assertRaises(ValueError):deploy(self.data,key,op)
            self.assertEqual((where/"user").read_bytes(),b"owned")
    def test_symlink(self):
        where=self.data/LOCATIONS["cinnamon"]
        where.parent.mkdir(parents=True)
        where.symlink_to(self.other)
        with self.assertRaises(ValueError):deploy(self.data,"cinnamon","remove")
        self.assertTrue(where.is_symlink())
    def test_redirected_directories(self):
        (self.data/"plasma").symlink_to(self.data)
        for op in ["status","install","remove"]:
            with self.assertRaises(ValueError):
                deploy(self.data,"plasma",op)
        self.assertFalse((self.data/"plasmoids").exists())

    def test_redirected_lock(self):
        store=self.data/"desktop-widgets-next-adapters"/"cinnamon"/"versions"
        store.mkdir(parents=True)
        lock=store/".lock"
        for redirect in [lambda:lock.symlink_to(self.other),lambda:lock.hardlink_to(self.other),lambda:os.mkfifo(lock)]:
            redirect()
            with self.assertRaises(ValueError):
                deploy(self.data,"cinnamon","install")
            lock.unlink()

    def test_changed_files(self):
        deploy(self.data,"plasma","install")
        extra=self.data/LOCATIONS["plasma"]/"handmade"
        extra.write_text("edits")
        with self.assertRaises(ValueError):deploy(self.data,"plasma","update")
        with self.assertRaises(ValueError):deploy(self.data,"plasma","remove")
        self.assertEqual(extra.read_text(),"edits")
if __name__=="__main__":unittest.main(verbosity=2)
