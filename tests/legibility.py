#!/usr/bin/python3
"""Exercise live low-contrast feedback without saving changes."""
from pathlib import Path
import json,os,sys,traceback
lab=Path(os.environ["DWN_LAB"])
root=Path(sys.argv[1])
assert root.is_relative_to(lab/"data/gnome-shell/extensions")
assert Path.home()==lab/"user" and os.environ["XDG_RUNTIME_DIR"]==str(lab/"runtime")
sys.path.insert(0,str(root/"studio"))
from main import App,GLib,Gtk,Gdk
app=App()
flag=lab/"legible-mark"
report={"states":[],"checks":[]}
dest=lab/"result/legible.json"
def save():
    dest.write_text(json.dumps(report,ensure_ascii=False,indent=2))
def crash(*args):
    report["error"]="".join(traceback.format_exception(*args))
    save()
    print(report["error"],flush=True)
    app.quit()
sys.excepthook=crash
def mark(w,name):
    state={"name":name,"warning":w.contrast_target,"page":w.page,"position":w.scroll.get_vadjustment().get_value(),
           "sample":w.preview.last_warning,"width":w.get_width(),"height":w.get_height(),
           "tooltip":w.contrast_button.get_tooltip_text()}
    report["states"].append(state)
    save()
    flag.write_text(name)
    while flag.exists():yield 42
def check(ok,msg):
    if not ok:raise AssertionError(msg)
    report["checks"].append(msg)
    save()
def scenario():
    w=app.get_active_window()
    yield 550
    w.set_value("linked-type",["calendar"])
    w.set_value("linked-appearance",["calendar"])
    w.set_value("theme-color-mode","light")
    w.set_value("theme-style","liquid")
    w.set_value("common-text-color","auto")
    w.set_value("common-transparency",0)
    w.navigate("appearance",focus="common-text-color")
    yield 740
    picker=w.controls["common-text-color"]
    auto=picker.get_prev_sibling()
    check(isinstance(auto,Gtk.ToggleButton) and auto.get_active() and not picker.get_sensitive(),"initial auto")
    check(not w.contrast_button.get_visible(),"no false warning at default")
    auto.set_active(False)
    custom=Gdk.RGBA()
    custom.parse("#ffffff")
    picker.set_rgba(custom)
    yield 680
    check(w.draft.raw("common-text-color").lower()=="#ffffff","user selected colour preserved")
    check(w.contrast_target=="calendar" and w.contrast_button.get_mapped(),"common warning available")
    yield from mark(w,"color")
    w.contrast_button.emit("clicked")
    yield 560
    check(w.page=="appearance" and w.rows["common-text-color"].has_css_class("dwn-arrival"),"direct access to common text colour")
    yield from mark(w,"destination")
    picker=w.controls["common-text-color"]
    auto=picker.get_prev_sibling()
    auto.set_active(True)
    yield 410
    check(not w.contrast_button.get_visible() and w.draft.raw("common-text-color")=="auto","automatic text removes warning")
    check(picker.get_rgba().red<.2,"swatch matches light mode")
    w.set_value("theme-color-mode","dark")
    yield 290
    check(picker.get_rgba().red>.9 and w.draft.raw("common-text-color")=="auto","automatic ink follows dark mode")
    w.set_value("common-transparency",95)
    yield 560
    check(w.contrast_target=="calendar","transparent plate detected")
    w.contrast_button.emit("clicked")
    yield 470
    check(w.page=="appearance" and w.rows["common-transparency"].has_css_class("dwn-arrival"),"transparency route")
    yield from mark(w,"alpha")
    w.set_value("common-transparency",0)
    w.set_value("linked-type",[])
    w.set_value("calendar-text-color","#121820")
    w.navigate("calendar")
    yield 600
    check(w.contrast_target=="calendar","independent text colour warning")
    w.contrast_button.emit("clicked")
    yield 530
    check(w.page=="calendar" and w.rows["calendar-text-color"].has_css_class("dwn-arrival"),"independent colour route")
    yield from mark(w,"independent")
    w.cancel()
    yield 570
    check(not w.draft.edits and w.store.get_string("calendar-text-color")=="auto","no settings persisted")
    save()
    w.close()
def ready(*_):
    it=scenario()
    def step():
        try:GLib.timeout_add(next(it),step)
        except StopIteration:save()
        except BaseException:crash(*sys.exc_info())
        return False
    GLib.idle_add(step)
app.connect_after("activate",ready)
code=app.run([sys.argv[0],"--page=home"])
save()
sys.exit(1 if "error" in report else code)
