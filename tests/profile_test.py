#!/usr/bin/python3
from pathlib import Path
import json,os,sys,tempfile,unittest
from unittest.mock import patch
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root/"build/desktop-widgets-next@local/studio"))

# All user file locations and the GSettings backend are redirected before GI loads.
sandbox=tempfile.TemporaryDirectory(prefix="next-unit-")
for component in ("data","config","runtime","cache"):
    path=Path(sandbox.name)/component
    path.mkdir(mode=0o700)
    os.environ["XDG_"+component.upper()+("_DIR" if component=="runtime" else "_HOME")]=str(path)
os.environ["GSETTINGS_BACKEND"]="memory"
from workspace import DATA,Draft,Conflict,settings,validate,SCHEMA,UI,MATERIAL,SURFACES
import migrate

class ProfileTests(unittest.TestCase):
    def setUp(self):
        for store in [settings(),settings(UI),settings(migrate.LEGACY,True),settings(migrate.MANAGER,True)]:
            for key in store.props.settings_schema.list_keys():
                store.reset(key)
        self.temp=tempfile.TemporaryDirectory(dir=sandbox.name)
        self.addCleanup(self.temp.cleanup)
        self.destination=Path(self.temp.name)/"desktop-widgets-next"
        self.legacy=self.destination.parent/"desktop-widgets"
        self.legacy.mkdir()
        self.replace=patch.object(migrate,"DATA",self.destination)
        self.replace.start()
        self.addCleanup(self.replace.stop)
        self.store=settings()
        self.draft=Draft(self.store)

    def test_edit_restore_and_external_edits(self):
        d=self.draft
        d.edit("widget-scale",1.5)
        self.assertEqual(self.store.get_double("widget-scale"),1)
        self.store.set_int("todo-width",400)
        self.assertEqual(d.raw("todo-width"),400)
        self.store.set_double("widget-scale",1.2)
        with self.assertRaises(Conflict): d.commit()
        self.assertEqual(d.get("widget-scale"),1.5)
        d.cancel()
        self.assertEqual(d.get("widget-scale"),1.2)
        d.defaults(["widget-scale"])
        d.commit()
        self.assertEqual(self.store.get_double("widget-scale"),1)
        self.assertEqual(self.store.get_int("todo-width"),400)

    def test_all_schema_defaults(self):
        for k in self.draft.schema.list_keys():
            if k not in migrate.INTERNAL:
                self.draft.defaults([k])
        self.assertFalse(self.draft.edits)
        for component in SURFACES:
            for suffix in MATERIAL:
                self.assertEqual(self.draft.get(component+"-"+suffix),self.draft.get("common-"+suffix))

    def test_independent_settings(self):
        d=self.draft
        d.edit("common-glass-radius",29)
        d.set_linked("dock",False)
        self.assertEqual(d.get("dock-glass-radius"),29)
        d.edit("dock-glass-radius",43)
        d.set_linked("dock",True)
        d.commit()
        d.set_linked("dock",False)
        self.assertEqual(d.get("dock-glass-radius"),43)
        self.assertEqual(d.get("topbar-glass-radius"),29)
        d.edit("theme-style","classic")
        self.assertEqual(d.get("terminal-style"),"classic")
        d.edit("theme-style","liquid")
        self.assertEqual(d.get("terminal-style"),"classic")

    def test_bad_input(self):
        for key,value in [("network-interface","/tmp"),("todo-width",0),("widget-scale",float("nan")),
                ("positions",'{"todo":{"x":4,"y":0}}'),("wallpaper-framing",'{"A":{"x":-1,"y":1}}'),
                ("folders-locations",'[{"uri":"https://example.com/"}]'),("weather-location",'{"name":"A"}'),
                ("terminal-theme-backup","{}"),("todo-body-font",'"}'),("calendar-text-color","#xxx")]:
            with self.subTest(key=key):
                with self.assertRaises(ValueError): self.draft.edit(key,value)
        self.assertFalse(self.draft.edits)

    def test_copy_and_retry(self):
        old=settings(migrate.LEGACY,True)
        old.set_string("theme-style","classic")
        old.set_int("weather-width",351)
        old.set_string("terminal-theme-backup",'{"keep":"legacy-only"}')
        old.set_string("positions",'{"todo":{"x":0.4,"y":0.3,"monitor":2,"connector":"DP-2"}}')
        data=dict(version=1,active=[dict(id="α",text="할 일",createdAt="2026-12-03T10:11:12.123Z")],completed=[])
        (self.legacy/"tasks.json").write_text(json.dumps(data))
        (self.legacy/"library.json").write_text('{"version":1,"items":[]}')
        before={p.name:p.read_bytes() for p in self.legacy.iterdir()}
        self.assertEqual(migrate.migrate()["mode"],"inspect")
        self.assertFalse(self.destination.exists())
        self.assertEqual(migrate.migrate(True)["mode"],"copied")
        self.assertEqual(migrate.migrate(True)["mode"],"already imported")
        self.assertEqual(migrate.migrate()["destination"],"same")
        self.assertEqual(self.store.get_string("positions"),old.get_string("positions"))
        self.assertEqual(self.store.get_int("weather-width"),351)
        self.assertEqual(self.store.get_string("terminal-theme-backup"),"{}")
        self.assertFalse(self.store.get_boolean("terminal-integration"))
        self.assertEqual(self.store.get_string("theme-style"),"classic")
        for name,content in before.items():
            self.assertEqual((self.destination/name).read_bytes(),content)
            self.assertEqual((self.legacy/name).read_bytes(),content)
        old.set_int("weather-width",352)
        self.assertEqual(migrate.migrate()["destination"],"used")
        with self.assertRaises(RuntimeError): migrate.migrate(True)
        self.assertEqual(self.store.get_int("weather-width"),351)

    def test_preview_hash_and_availability(self):
        self.assertFalse(migrate.migrate()["available"])
        with self.assertRaisesRegex(RuntimeError,"No Desktop Widgets"):
            migrate.migrate(True)
        self.assertFalse(self.destination.exists())
        old=settings(migrate.LEGACY,True)
        old.set_int("weather-width",351)
        preview=migrate.migrate()
        self.assertTrue(preview["available"])
        self.assertEqual(preview["destination"],"unused")
        old.set_int("weather-width",380)
        with self.assertRaisesRegex(RuntimeError,"changed while reading"):
            migrate.migrate(True,preview["sha256"])
        self.assertFalse(self.destination.exists())
        self.assertIsNone(self.store.get_user_value("weather-width"))
        self.assertEqual(migrate.migrate(True,migrate.migrate()["sha256"])["mode"],"copied")
        self.assertEqual(self.store.get_int("weather-width"),380)

    def test_import_uses_runtime_decoder(self):
        item=dict(uri="file:///demo/x",kind="image",lastUsed="2026-11-01")
        task=dict(createdAt="2026-11-01",id="row",text="할 일")
        for name,case in [
            ("library.json",dict(version=1,items=[item,item])),
            ("library.json",dict(version=True,items=[item])),
            ("library.json",dict(version=1,items=[dict(item,uri="file://remote/x")])),
            ("tasks.json",dict(version=1,active=[dict(task,id="x"*1025)],completed=[])),
            ("tasks.json",dict(version=1,active=[dict(task,text="test\x00")],completed=[])),
            ("tasks.json",dict(version=True,active=[],completed=[])),
        ]:
            file=self.legacy/name
            raw=json.dumps(case).encode()
            file.write_bytes(raw)
            with self.subTest(name=name),self.assertRaises(ValueError):
                migrate.migrate(True)
            self.assertEqual(file.read_bytes(),raw)
            self.assertFalse(self.destination.exists())
            file.unlink()

    def test_data_safety(self):
        src=self.legacy/"tasks.json"
        src.write_text('{"version":2}')
        with self.assertRaises(ValueError): migrate.migrate(True)
        self.assertFalse(self.destination.exists())
        src.unlink()
        src.symlink_to(__file__)
        with self.assertRaises(ValueError): migrate.migrate(True)
        src.unlink()
        self.destination.mkdir()
        with self.assertRaises(RuntimeError): migrate.migrate(True)

    def test_interrupted_commit(self):
        *_,digest=migrate.snapshot()
        self.destination.mkdir()
        (self.destination/migrate.PENDING).write_text(digest)
        self.assertEqual(migrate.migrate(True)["mode"],"copied")
        self.assertFalse((self.destination/migrate.PENDING).exists())

if __name__=="__main__":
    unittest.main()
