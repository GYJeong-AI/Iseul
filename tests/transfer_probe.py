#!/usr/bin/python3
import json,sys,os,traceback,time
from pathlib import Path
ROOT=Path(sys.argv[1])
LAB=Path(os.environ["DWN_LAB"])
assert ROOT.is_relative_to(LAB) and Path.home()==LAB/"user"
sys.path.insert(0,str(ROOT/"studio"))
from main import App,Studio,GLib,Gio,Gtk
app=App()
record={"checks":[],"shots":[]}
flag=LAB/"transfer-shot"
dest=LAB/"result"/"transfer.json"
export=LAB/"user"/"profile.dwn"
def save():
    dest.write_text(json.dumps(record,ensure_ascii=False,indent=2))
def ok(value,name):
    if not value:raise AssertionError(name)
    record["checks"].append(name)
    save()
def error(*info):
    record["error"]="".join(traceback.format_exception(*info))
    save()
    print(record["error"],flush=True)
    app.quit()
sys.excepthook=error
def until(f,label,limit=6):
    start=time.monotonic()
    while not f():
        if time.monotonic()-start>limit:raise TimeoutError(label)
        yield 50
def shot(name):
    record["shots"].append(name)
    save()
    flag.write_text(name)
    yield from until(lambda:not flag.exists(),name)
def scenario():
    w=app.get_active_window()
    ok(isinstance(w,Studio) and w.get_mapped(),"mapped Studio for transfer")
    ok(w.page=="app" and all(k in w.controls for k in ("backup","restore","import","defaults")),"data actions reachable")
    task=LAB/"data/desktop-widgets-next/tasks.json"
    before=task.read_bytes()
    yield from shot("data-page")
    w.controls["backup"].activate()
    yield 700
    windows=[a for a in Gtk.Window.get_toplevels() if a.get_visible() and a!=w]
    record["dialogs"]=[str(type(x)) for x in windows]
    save()
    if windows:
        yield from shot("backup-picker")
        windows[-1].close()
        yield 400
    ok(w.active_transfer is None and task.read_bytes()==before,"cancel picker preserves files")
    w.transfer("backup",export)
    ok(w.active_transfer is not None,"backup process launched")
    yield from until(lambda: not w.active_transfer,"backup")
    ok(export.is_file() and export.stat().st_mode&0o777==0o600,"backup is private")
    original=export.read_bytes()
    w.transfer("backup",export)
    yield from until(lambda: not w.active_transfer,"duplicate")
    ok(export.read_bytes()==original,"no overwrite")
    w.store.set_int("common-glass-radius",20)
    task.write_text('{"version":1,"active":[],"completed":[]}')
    changed=task.read_bytes()
    Gio.Settings.sync()
    yield 550
    w.transfer("restore",export)
    yield from until(w.get_visible_dialog,"confirm transfer")
    yield 400
    yield from shot("restore-confirm")
    w.get_visible_dialog().close()
    yield 500
    ok(task.read_bytes()==changed and w.store.get_int("common-glass-radius")==20,"cancel before replacing")
    w.transfer("restore",export)
    yield from until(w.get_visible_dialog,"second confirmation")
    yield 370
    dlg=w.get_visible_dialog()
    dlg.emit("response","yes")
    dlg.close()
    yield from until(lambda: not w.active_transfer,"restore")
    yield 580
    ok(task.read_bytes()==before,"tasks byte-identical after restore")
    ok(w.store.get_int("common-glass-radius")==41,"restored settings in existing window")
    ok(len(list((LAB/"state/desktop-widgets-next").glob("before-*.dwn")))==1,"pre-restore snapshot")
    ok(not (LAB/"state/desktop-widgets-next/restore.json").exists(),"no unfinished journal")
    w.navigate("appearance")
    yield 520
    yield from shot("values-back")
    w.close()
def migration():
    from migrate import LEGACY,settings,DATA
    w=app.get_active_window()
    registry=settings(LEGACY,True)
    state=w.desktop
    source=LAB/"data/desktop-widgets/tasks.json"
    destination=DATA/"tasks.json"
    original=source.read_bytes()
    dormant=bool(os.environ.get("DWN_DETAIL"))
    if dormant:
        yield from until(lambda:state.can_start,"Next installed but off")
        ok(state.state=="inactive","v41 installed but off")
    else:
        yield from until(lambda:state.state=="legacy","v41 status "+state.state)
        ok(not state.can_start and not w.power.get_visible(),"v41 has priority")
    ok(not DATA.exists(),"unused profile")
    yield from shot("old-status")
    def confirm():
        dialog=w.get_visible_dialog()
        dialog.emit("response","yes")
        dialog.close()
    def preview():
        w.controls["import"].activate()
        yield from until(w.get_visible_dialog,"import preview")
        yield 420
    w.navigate("home")
    yield 470
    ok(w.import_shortcut and w.banner.get_revealed() and w.banner.get_button_label(),
       "home offers a direct preview on a blank profile")
    ok(w.home_start.get_visible()==dormant,"start without import offered only when inactive")
    yield from shot("welcome")
    if dormant:
        w.home_start.activate()
        yield from until(w.get_visible_dialog,"enable confirmation")
        yield 390
        yield from shot("without-import")
        w.get_visible_dialog().close()
        yield 520
        ok(state.can_start and not DATA.exists() and source.read_bytes()==original,
           "declining start leaves both profiles and extensions alone")
    w.banner.emit("button-clicked")
    yield from until(w.get_visible_dialog,"direct preview")
    yield 380
    yield from shot("import-preview")
    w.get_visible_dialog().close()
    yield 460
    ok(not DATA.exists() and source.read_bytes()==original,"cancel is read-only")
    w.navigate("app")
    yield 380
    yield from preview()
    registry.set_int("calendar-glass-radius",42)
    Gio.Settings.sync()
    confirm()
    yield from until(lambda:not w.active_transfer,"recheck snapshot")
    yield 660
    ok(not DATA.exists() and not w.store.get_string("migration-id"),"stale snapshot rejected")
    yield from shot("outdated")
    yield from preview()
    confirm()
    ok(w.active_transfer and not w.get_sensitive(),"protect changes during import")
    yield from until(lambda:not w.active_transfer,"import")
    yield 690
    ok(w.get_sensitive() and w.store.get_int("calendar-glass-radius")==42,"settings imported")
    ok(destination.read_bytes()==original==source.read_bytes(),"source and destination unchanged bytes")
    ok(not (DATA/".import-pending").exists(),"commit complete")
    if dormant:ok(state.can_start,"both extensions remained off")
    else:ok(not state.can_start,"cannot enable while v41 is active")
    ok(not w.import_shortcut,"do not prompt a second time")
    yield from shot("import-done")
    yield from until(lambda:state.can_start,"v41 inactive")
    w.navigate("home")
    yield 520
    ok(w.banner.get_revealed(),"Enable in home banner")
    yield from shot("preview-desktop")
    w.banner.emit("button-clicked")
    yield from until(w.get_visible_dialog,"confirm activation")
    yield 330
    yield from shot("activate-confirm")
    confirm()
    yield from until(lambda:state.state=="active","Next activated")
    yield 900
    ok(not w.banner.get_revealed(),"hide banner after startup")
    yield from shot("active-desktop")
    w.navigate("app")
    yield 540
    ok(w.power.get_visible() and state.can_stop,"turn off in app")
    w.power.emit("clicked")
    yield from until(lambda:state.can_start,"Next stopped")
    yield 700
    ok(source.read_bytes()==original==destination.read_bytes(),"toggles retain tasks")
    yield from shot("inactive-again")
    w.close()

def run():
    if os.environ.get("DWN_CASE")=="io":
        from io_checks import input_checks
        it=input_checks(app.get_active_window(),LAB,until,shot,ok)
    else:
        it=migration() if os.environ.get("DWN_CASE")=="migration" else scenario()
    def step():
        try:GLib.timeout_add(next(it),step)
        except StopIteration:save()
        except BaseException:error(*sys.exc_info())
        return False
    GLib.timeout_add(810,step)
app.connect_after("activate",lambda *_:run())
code=app.run([sys.argv[0],"--page=app"])
save()
sys.exit(1 if "error" in record else code)
