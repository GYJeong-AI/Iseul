#!/usr/bin/python3
"""Damage/interrupt/recover private snapshots. No account data or D-Bus."""
from pathlib import Path
import base64,json,os,sys,tempfile,unittest
from unittest.mock import patch
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"build/desktop-widgets-next@local/studio"))
sandbox=tempfile.TemporaryDirectory(prefix="dwn-profile-")
os.environ["HOME"]=sandbox.name
for name in ("data","config","runtime","cache","state"):
    path=Path(sandbox.name)/name
    path.mkdir(mode=0o700)
    os.environ["XDG_"+name.upper()+("_DIR" if name=="runtime" else "_HOME")]=str(path)
os.environ["GSETTINGS_BACKEND"]="memory"
os.environ.pop("DBUS_SESSION_BUS_ADDRESS",None)
import archive as arc
from workspace import SCHEMA,UI,settings

class Archive(unittest.TestCase):
    def setUp(self):
        self.store=settings()
        self.ui=settings(UI)
        for node in (self.store,self.ui):
            for k in node.props.settings_schema.list_keys(): node.reset(k)
        temp=tempfile.TemporaryDirectory(dir=sandbox.name)
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        state=self.root/'state'
        mocked=patch.multiple(arc,DATA=self.root/"data",STATE=state,JOURNAL=state/"restore.json")
        mocked.start()
        self.addCleanup(mocked.stop)
        arc.DATA.mkdir()
        self.task=arc.DATA/"tasks.json"
        self.task.write_bytes('{"version":1,"active":[{"text":"고운 아침","id":"a","createdAt":"2026-10-15"}],"completed":[]}'.encode())
        self.store.set_double("widget-scale",1.25)
        self.store.set_boolean("calendar-visible",True)
        self.store.set_strv("linked-appearance",["calendar","topbar"])
        self.ui.set_int("window-width",1234)
        self.old=arc.snapshot()
        self.export=self.root/"보관.dwn"
        self.summary=arc.backup(self.export)

    def change(self):
        self.store.set_double("widget-scale",1.35)
        self.store.set_int("calendar-width",295)
        self.ui.set_int("window-width",976)
        self.task.write_text('{"version":1,"active":[],"completed":[]}')
        (arc.DATA/"library.json").write_text('{"version":1,"items":[]}')

    def test_roundtrip(self):
        self.change()
        mid=arc.snapshot()
        self.assertEqual(arc.restore(self.export)["mode"],"inspect")
        self.assertEqual(mid,arc.snapshot())
        original=arc.restore(self.export,True,self.summary['sha256'])
        self.assertEqual(self.old,arc.snapshot())
        self.assertEqual(arc.restore(self.export,True)["mode"],"unchanged")
        self.assertEqual(arc.restore(Path(original['safety']),True)["mode"],"restored")
        self.assertEqual(mid,arc.snapshot())
        self.assertFalse(arc.JOURNAL.exists())
        self.assertEqual(self.export.stat().st_mode&0o777,0o600)

    def test_caption_and_terminal_boundaries(self):
        self.store.set_boolean("terminal-integration",True)
        self.assertFalse(arc.SKIP & set(arc.snapshot()["settings"][SCHEMA]))
        self.store.set_string("terminal-theme-backup",'{"application":{}}')
        with self.assertRaises(RuntimeError): arc.restore(self.export,True)
        self.assertTrue(self.store.get_boolean("terminal-integration"))
        self.assertEqual(self.store.get_string("terminal-theme-backup"),'{"application":{}}')

    def test_interrupt_and_recover(self):
        self.change()
        mid=arc.snapshot()
        real=arc.sync
        def sudden(folder):
            if folder==arc.DATA: raise OSError("interrupted")
            real(folder)
        with patch.object(arc,'sync',side_effect=sudden):
            with self.assertRaises(OSError): arc.restore(self.export,True)
        self.assertTrue(arc.JOURNAL.exists())
        self.assertNotEqual(mid,arc.snapshot())
        with self.assertRaises(RuntimeError): arc.restore(self.export,True)
        self.assertEqual(arc.recover()['mode'],'recovered')
        self.assertEqual(mid,arc.snapshot())
        self.assertEqual(arc.recover()['mode'],'ready')

    def test_unrelated_preference_during_restore(self):
        self.change()
        real=arc.sync
        def external(folder):
            real(folder)
            if folder==arc.DATA:
                self.store.set_boolean("calendar-visible",False)
        with patch.object(arc,'sync',side_effect=external):
            arc.restore(self.export,True)
        self.assertFalse(self.store.get_boolean("calendar-visible"))
        self.assertEqual(self.store.get_double("widget-scale"),1.25)
        self.assertFalse(arc.JOURNAL.exists())

    def test_overlapping_preference_during_restore(self):
        self.change()
        real=arc.sync
        def external(folder):
            real(folder)
            if folder==arc.DATA:
                self.store.set_double("widget-scale",1.5)
        with patch.object(arc,'sync',side_effect=external):
            with self.assertRaises(RuntimeError): arc.restore(self.export,True)
        self.assertEqual(self.store.get_double("widget-scale"),1.5)
        self.assertTrue(arc.JOURNAL.exists())
        with self.assertRaises(RuntimeError): arc.recover()
        self.store.set_double("widget-scale",1.35)
        self.store.set_boolean("calendar-visible",False)
        self.assertEqual(arc.recover()["mode"],"recovered")
        self.assertFalse(self.store.get_boolean("calendar-visible"))

    def test_noncanonical_file_rejected_before_write(self):
        body=arc.snapshot()
        # Same decoded bytes, but not the encoding snapshot() can reproduce.
        body["files"]["music-links.json"]="e31="
        data=self.root/"alias.dwn"
        arc.write_private(data,arc.encode(dict(body=body,sha256=arc.digest(body))))
        with self.assertRaises(ValueError): arc.restore(data,True)
        self.assertFalse(arc.JOURNAL.exists())
        self.assertEqual(self.old,arc.snapshot())

    def test_modified_source(self):
        self.change()
        mid=arc.snapshot()
        with self.assertRaises(ValueError): arc.restore(self.export,True,'0'*64)
        damaged=json.loads(self.export.read_bytes())
        damaged["body"]["settings"][SCHEMA]["widget-scale"]=1.45
        self.export.write_text(json.dumps(damaged))
        with self.assertRaises(ValueError): arc.restore(self.export,True)
        self.assertEqual(mid,arc.snapshot())

    def test_guard_path(self):
        with self.assertRaises(FileExistsError): arc.backup(self.export)
        symlink=self.root/"link"
        symlink.symlink_to(self.export)
        with self.assertRaises(OSError): arc.restore(symlink,True)
        with self.assertRaises(ValueError): arc.backup(arc.DATA/"assets.json")
        self.assertEqual(self.old,arc.snapshot())

    def test_invalid_contents(self):
        for key,value in [('terminal-integration',True),('calendar-visible','true'),('calendar-width',False),
            ('no-such-key',4),('wallpaper-uri','file:///foo\x00'),('common-glass-radius',70)]:
            body=arc.snapshot()
            body['settings'][SCHEMA][key]=value
            with self.assertRaises(ValueError): arc.validate_payload(body)
        body=arc.snapshot()
        body['files']['../tasks.json']=base64.b64encode(b'{}').decode()
        with self.assertRaises(ValueError): arc.validate_payload(body)

    def test_reject_unreadable_profile_before_writing(self):
        body=arc.snapshot()
        data=b'{"version":1,"items":[],"items":[]}'
        body['files']["library.json"]=base64.b64encode(data).decode()
        arc.write_private(self.root/"invalid.dwn",arc.encode(dict(body=body,sha256=arc.digest(body))))
        with self.assertRaises(ValueError):
            arc.restore(self.root/"invalid.dwn",True)
        self.assertEqual(arc.snapshot(),self.old)
        self.assertFalse(arc.JOURNAL.exists())

    def test_partial_unknown_data(self):
        self.change()
        data=self.root/"data"/"unknown-file"
        data.write_bytes(b"future")
        self.task.write_bytes(b"bad")
        with self.assertRaises(ValueError): arc.restore(self.export,True)
        self.assertEqual(data.read_bytes(),b"future")
        self.assertEqual(self.task.read_bytes(),b"bad")

if __name__=='__main__': unittest.main()
