#!/usr/bin/python3
"""The installer must reject incompatible and incomplete builds without switching."""
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
import manage
import doctor

class Host(unittest.TestCase):
    def test_arch_never_executes(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'fake'
            path.write_bytes(b'!not executable')
            self.assertIsNone(doctor.elf_machine(path))
            header=b'\x7fELF'+bytes([2,1])+bytes(12)
            path.write_bytes(header+bytes([62,0]))
            self.assertEqual(doctor.elf_machine(path),62)
            path.write_bytes(header[:5]+bytes([2])+header[6:]+bytes([0,183]))
            self.assertEqual(doctor.elf_machine(path),183)

    def test_version_requirements(self):
        engine=manage.DEFAULT/"dw-engine"
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/"test"
            path.write_bytes(b'\0GLIBC_2.9\0GLIBC_2.39\0GLIBC_2.14\0')
            self.assertEqual(doctor.libc_floor(path),(2,39))
            path.write_bytes(engine.read_bytes()+b'\0GLIBC_2.39\0')
            with patch.object(doctor.os,"confstr",return_value="glibc 2.38"):
                report=doctor.native_checks([("dw-engine",path)])
            self.assertEqual(report[-1]["status"],"FAIL")
            self.assertIn("requires glibc",report[-1]["value"])

    def test_incompatible_build(self):
        with tempfile.TemporaryDirectory() as temp:
            folder=Path(temp)/'bad'
            shutil.copytree(manage.DEFAULT,folder)
            path=folder/'dw-engine'
            with path.open('r+b') as f:
                f.seek(18)
                f.write(b'\0\0')
            checks=folder/'checksums.json'
            index=json.loads(checks.read_bytes())
            index['dw-engine']=manage.sha(path)
            checks.write_text(json.dumps(index))
            manage.verify(folder)
            m=manage.Deployer(Path(temp)/'data')
            with patch.object(manage,'guard_idle'),patch.object(doctor.subprocess,'run') as run:
                run.side_effect=OSError("missing")
                with self.assertRaisesRegex(RuntimeError,'dw-engine'):
                    m.switch('install',folder)
            self.assertFalse(m.target.exists())
            self.assertFalse(m.entry.exists())
            self.assertFalse(m.journal.exists())
            self.assertEqual(m.releases_list(),[])

    def test_private_probe(self):
        calls=[]
        class Check:
            def __init__(self,argv,**kwargs):
                calls.append(kwargs)
                self.stdout='GNOME Shell 47.1' if argv[0].endswith('gnome-shell') else '[]'
        with patch.object(doctor.subprocess,'run',Check):
            info=doctor.diagnose(manage.DEFAULT,manage.verify(manage.DEFAULT))
        self.assertTrue(info['ready'],info)
        self.assertEqual(len(calls),2)
        for item in calls:
            env=item['env']
            self.assertTrue(item['timeout']>0)
            self.assertFalse(Path(env['HOME']).exists())
            for name in ('DBUS_SESSION_BUS_ADDRESS','DISPLAY','WAYLAND_DISPLAY','LD_PRELOAD','PYTHONPATH'):
                self.assertNotIn(name,env)
            self.assertEqual(env['GSETTINGS_BACKEND'],'memory')
            self.assertEqual(Path(env['GST_REGISTRY']).parent,Path(env['HOME']))

    def test_check_system(self):
        original=manage.verify(manage.DEFAULT)
        result=doctor.diagnose(manage.DEFAULT,original)
        self.assertTrue(result['ready'],result)
        self.assertEqual(manage.verify(manage.DEFAULT),original)

if __name__=='__main__':unittest.main()
