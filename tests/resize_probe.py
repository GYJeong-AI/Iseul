#!/usr/bin/python3
"""Exercise split-view and search allocation changes on a private display."""
import os, json, sys, time, traceback
from pathlib import Path

root = Path(sys.argv[1])
lab = Path(os.environ["DWN_LAB"])
assert root.is_relative_to(lab/"data/gnome-shell/extensions")
assert Path.home()==lab/"user" and os.environ["XDG_RUNTIME_DIR"]==str(lab/"runtime")
sys.path.insert(0,str(root/"studio"))
from main import App, Studio, Gtk, Adw, GLib

app=App()
detail=bool(os.environ.get("DWN_DETAIL"))
observations={"paths":{}, "sizes":[], "sequence":[]}
output=lab/"result"/"resize.json"

def identify(item):
    return hex(hash(item))

def trace(w,label):
    mark=dict(label=label,time=time.time(),size=[w.get_width(), w.get_height()],
              sidebar=w.split.get_show_sidebar(),collapsed=w.split.get_collapsed(),
              search=[w.search.get_width(),w.search.get_height()])
    observations["sequence"].append(mark)
    if not detail:return
    print(json.dumps(mark),flush=True)
    def walk(item, parent, index):
        if not item: return
        kind=type(item).__name__
        css='.'+'.'.join(item.get_css_classes()) if item.get_css_classes() else ''
        path=parent+'/'+kind+css+'['+str(index)+']'
        if isinstance(item,(Gtk.Revealer,Gtk.Text,Gtk.Box,Gtk.Label,Gtk.SearchEntry)):
            paths=observations["paths"].setdefault(identify(item),[])
            if not paths or paths[-1]["path"]!=path:
                paths.append(dict(label=label,path=path,width=item.get_width()))
        child=item.get_first_child()
        i=0
        while child:
            walk(child,path,i)
            child=child.get_next_sibling()
            i+=1
    walk(w,'',0)

def scenario():
    w=app.get_active_window()
    assert isinstance(w,Studio) and w.get_mapped()
    clock=w.get_frame_clock()
    def paint(*_):
        observations["sizes"].append([time.time(),w.get_width(), w.get_height(),
            w.split.get_show_sidebar(), w.split.get_collapsed(), w.search.get_width(), w.toolbar.get_width()])
    sig=clock.connect_after("after-paint",paint)
    for page in ("home","appearance","wallpaper","calendar"):
        w.navigate(page)
        yield 420
        for mode in ("with-close","direct","open","search"):
            label=page+'-'+mode
            w.set_default_size(1120,760)
            w.split.set_show_sidebar(True)
            yield 430
            trace(w,label+'-wide')
            if mode=="search":
                w.go_search()
                w.search.set_text("calendar")
                yield 230
            if mode=="open":
                w.split.set_show_sidebar(False)
                yield 435
            w.set_default_size(480,554)
            if mode=="with-close":
                w.split.set_show_sidebar(False)
            yield 605
            trace(w,label+'-narrow')
            if mode=="open" or mode=="search":
                w.split.set_show_sidebar(True)
                yield 435
                w.search.set_text("")
            w.set_default_size(900,735)
            yield 485
            trace(w,label+'-medium')
            output.write_text(json.dumps(observations))
    clock.disconnect(sig)
    w.close()

def schedule(*_):
    iterator=scenario()
    def step():
        try:
            GLib.timeout_add(next(iterator),step)
        except StopIteration:pass
        except BaseException:
            observations["exception"]=traceback.format_exc()
            output.write_text(json.dumps(observations))
            app.quit()
        return False
    GLib.timeout_add(900,step)
app.connect_after("activate",schedule)
code=app.run([sys.argv[0],"--page=home"])
sys.exit(1 if "exception" in observations else code)
