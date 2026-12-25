#!/usr/bin/python3
"""GTK focus, overflow and live style probes in a private Wayland session."""
import os,json,sys,time,traceback
from pathlib import Path
root=Path(sys.argv[1])
lab=Path(os.environ["DWN_LAB"])
assert root.is_relative_to(lab/"data/gnome-shell/extensions")
assert Path.home()==lab/"user" and os.environ["XDG_RUNTIME_DIR"]==str(lab/"runtime")
sys.path.insert(0,str(root/"studio"))
from main import App,Studio,PAGES,GLib,Gio,Gtk,Adw,Gdk
app=App()
flag=lab/"access-step"
dest=lab/"result"/"access.json"
record={"checks":[],"layouts":[],"keys":[],"stages":[]}
def save():
    dest.write_text(json.dumps(record,indent=2,ensure_ascii=False))
def ok(value,text):
    if not value:raise AssertionError(text)
    record["checks"].append(text)
    save()
def error(*args):
    record["error"]="".join(traceback.format_exception(*args))
    save()
    print(record["error"],flush=True)
    app.quit()
sys.excepthook=error

def mark(w,name):
    record["stages"].append(name)
    save()
    flag.write_text(name)
    start=time.monotonic()
    while flag.exists():
        if time.monotonic()-start>15: raise TimeoutError(name)
        yield 36
    yield 280
    focus=w.get_focus()
    record["keys"].append([name,w.page,focus.get_name() if focus else None,w.search.get_text()])

def rect(a,parent):
    if a is None: return []
    ok,r=a.compute_bounds(parent)
    if ok: return [round(x) for x in (r.get_x(),r.get_y(),r.get_width(),r.get_height())]
    return []

def inspect(w,font):
    issues=[]
    controls=focusable=0
    def visit(widget):
        nonlocal controls,focusable
        if not widget.get_mapped(): return
        if widget.get_focusable(): focusable+=1
        r=rect(widget,w)
        if isinstance(widget,Gtk.Label):
            if widget.get_layout().is_ellipsized():
                issues.append(["ellipsis",widget.get_text()[:64],r])
        if isinstance(widget,(Gtk.Button,Gtk.Switch,Gtk.SpinButton,Gtk.Scale,Gtk.CheckButton,Gtk.DropDown,Gtk.Entry,Gtk.SearchEntry)):
            controls+=1
            if r and (r[0]<-1 or r[0]+r[2]>w.get_width()+1):
                issues.append(["control-x",widget.get_name(),r])
        child=widget.get_first_child()
        while child:
            visit(child)
            child=child.get_next_sibling()
    visit(w.toolbar)
    w_info={"font":font,"page":w.page,"size":[w.get_width(),w.get_height()],"toolbar":rect(w.toolbar,w),
          "layout":w.split.get_collapsed(),"sidebar":w.split.get_show_sidebar(),"focusable":focusable,
          "controls":controls,"issues":issues,"scroll":rect(w.scroll,w)}
    record["layouts"].append(w_info)
    save()

def scenario():
    w=app.get_active_window()
    ok(isinstance(w,Studio) and w.get_mapped(),"mapped")
    yield from mark(w,"start")
    yield from mark(w,"find")
    ok(w.search.get_text()=="calendar","Ctrl+F followed by typing")
    if hasattr(w,"search_index"):
        yield from mark(w,"result")
        ok(w.get_focus()==w.results.get_first_child(),"Arrow down selects the first search match")
    yield from mark(w,"open")
    ok(w.page=="calendar","enter navigates")
    ok(w.get_focus() and w.get_focus().is_ancestor(w.body),"Enter leaves search for controls")
    w.go_search()
    w.search.set_text("calendar-title-size")
    w.first_result()
    yield 340
    target="calendar-type-linked" if "calendar" in w.draft.get("linked-type") else "calendar-title-size"
    ok(w.get_focus()==w.controls[target] or w.get_focus().is_ancestor(w.controls[target]),"Focus type edit or matching link")
    w.go_search()
    w.search.set_text("theme-color-mode")
    w.first_result()
    yield 350
    ok(w.get_focus().is_ancestor(w.controls["theme-color-mode"]),"Focus active segment")
    w.go_search()
    w.search.set_text("backup")
    w.first_result()
    yield 350
    ok(w.get_focus()==w.controls["backup"],"Find the backup action")
    w.go_search()
    w.search.set_text("calendar")
    w.first_result()
    yield 350
    yield from mark(w,"go-back")
    yield from mark(w,"go-home")
    ok(w.page=="home","Alt+Home")
    yield from mark(w,"sidebar")
    ok(not w.split.get_show_sidebar(),"F9 collapses navigation")
    yield from mark(w,"sidebar-back")
    ok(w.split.get_show_sidebar(),"F9 expands navigation")
    yield from mark(w,"tab-focus")
    ok(w.get_focus() is not None,"keyboard has focus")
    w.set_value("widget-scale",1.07)
    yield from mark(w,"save")
    ok(not w.draft.edits and w.store.get_double("widget-scale")==1.07,"Ctrl+S")
    w.set_value("widget-scale",1.)
    w.apply()
    w.set_default_size(480,554)
    w.split.set_show_sidebar(False)
    yield 780
    gtk=w.get_settings()
    initial=gtk.get_property("gtk-font-name")
    for font in (initial,"Sans 16"):
        gtk.set_property("gtk-font-name",font)
        yield 260
        for page in PAGES:
            w.navigate(page)
            yield 300
            inspect(w,font)
            if page=="home" and hasattr(w,"show_layout"):
                yield from mark(w,("normal-" if font==initial else "large-")+"home")
                w.show_layout()
                yield 450
                yield from mark(w,("normal-" if font==initial else "large-")+"editor")
                editor=w.layout_editor
                bounds=[rect(x,w) for x in [editor.preview,editor.picker,editor.cancel,editor.done,editor.reset,
                                           editor.note,*editor.controls.values()]]
                record.setdefault("editors",[]).append({"bounds":bounds,"font":font,
                    "window":[w.get_width(),w.get_height()],"ellipsis":editor.note.get_layout().is_ellipsized()})
                ok(all(r and r[0]>=0 and r[1]>=0 and r[0]+r[2]<=w.get_width()+1 and r[1]+r[3]<=w.get_height()+1
                       and r[2]>0 and r[3]>0 for r in bounds),"Visible arrangement controls "+font)
                editor.dialog.close()
                yield 386
                ok(not w.layout_editor,"Closed overlay "+font)
                del editor
            if page in ("appearance","calendar","wallpaper","terminal","app"):
                yield from mark(w,("normal-" if font==initial else "large-")+page)
    ok(not any(l["issues"] for l in record["layouts"]),"No clipped titles or off-screen buttons")
    gtk.set_property("gtk-font-name",initial)
    w.set_default_size(1000,732)
    yield 460
    w.navigate("appearance")
    yield 550
    yield from mark(w,"high")
    record["highContrast"]=w.style.get_high_contrast()
    record["reducedMotion"]=w.reduced()
    if "theme-color-mode" in w.controls:
        bar=w.controls["theme-color-mode"]
        bar.buttons[-1].set_active(True)
        record["motionTick"]=bar.tick
    yield from mark(w,"high-after")
    w.cancel()
    w.navigate("home")
    yield 450
    yield from mark(w,"off")
    w.close()
def run():
    it=scenario()
    def step():
        try: GLib.timeout_add(next(it),step)
        except StopIteration:save()
        except BaseException:error(*sys.exc_info())
        return False
    GLib.timeout_add(940,step)
app.connect_after("activate",lambda *_:run())
code=app.run([sys.argv[0],"--page=home"])
save()
sys.exit(1 if "error" in record else code)
