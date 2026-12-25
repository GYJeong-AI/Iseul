#!/usr/bin/python3
"""Read the mapped client's actual control bounds. All actions come through input devices."""
import os,sys,json
from pathlib import Path
lab=Path(os.environ["DWN_LAB"])
root=Path(sys.argv[1])
assert root.is_relative_to(lab/"data/gnome-shell/extensions")
assert Path.home()==lab/"user" and os.environ["XDG_RUNTIME_DIR"]==str(lab/"runtime")
sys.path.insert(0,str(root/"studio"))
from main import App,GLib,Gtk
from controls import Segments
app=App()
flag=lab/"tour-request"
observer=None
def inspect():
    global observer
    if not flag.exists():return True
    w=app.get_active_window()
    if not w or not w.get_mapped():return True
    if sys.argv[2:]==["fit"] and w.page=="home" and not w.preview_exact:
        w.exact.set_active(True)
        return True
    controls={}
    def save(k,c):
        ok,r=c.compute_bounds(w)
        if not ok or not c.get_mapped():return
        controls[k]=[round(v,1) for v in (r.get_x(),r.get_y(),r.get_width(),r.get_height())]
    for k,c in w.controls.items():
        save(k,c)
        if isinstance(c,Segments):
            for opt,button in zip(c.values,c.buttons):
                save(k+"/"+str(opt),button)
    for k,c in w.sidebar_switches.items():save("switch/"+k,c)
    for k,row in w.rows.items():
        def locate(node):
            if isinstance(node,Gtk.Scale):
                save("scale/"+k,node)
                return
            child=node.get_first_child()
            while child:
                locate(child)
                child=child.get_next_sibling()
        locate(row)
    for k,c in w.nav_items.items():save("nav/"+k,c)
    for k,c in (("cancel",w.cancel_button),("apply",w.apply_button),("scroll",w.scroll),
                ("preview",w.preview),("back",w.previous),("find",w.search)):
        if c:save(k,c)
    page=dict(origin=list(w.get_surface_transform()),size=[w.get_width(),w.get_height()],
              keys=sorted(w.draft.edits),controls=controls,page=w.page,
              linked=w.draft.get("linked-appearance"),material=w.draft.get("theme-style"),
              mode=w.draft.get("theme-color-mode"))
    if os.environ.get('DWN_CASE')=='studio_pointer':
        if flag.read_bytes()==b'trace':
            from pointer_probe import Trace
            assert observer is None
            observer=Trace(w)
        if flag.read_bytes()==b'finish':
            assert observer is not None
            (lab/'result/pointer-client.json').write_text(json.dumps(observer.finish()))
            observer=None
    if os.environ.get('DWN_CASE') in ('page_motion', 'studio_controls','studio_pointer'):
        fading=(w.stack.get_transition_running() or bool(getattr(w.container,'old',None)) or
                bool(getattr(getattr(w,'brightness',None),'tick',0)))
        page.update(pages=w.stack.get_pages().get_n_items(), fading=fading)
        # Check static comparison frames after the actual crossfade. Software
        # guests can still be showing the previous page after the usual 450ms.
        # Timed navigation samples and video must retain the complete gesture.
        if flag.read_bytes()==b'settled' and fading:
            return True
    if w.page=="home" and w.preview:
        p=w.preview
        current=getattr(getattr(w,'extents',None),'current',None)
        page.update(area=p.area,view=p.viewbox,hits=p.hits,
                    display=w.current_monitor(),measured=bool(current),exact=w.preview_exact,
                    shapes=current.cards if current else {},desktop=w.desktop.state)
    if w.monitor_selector:
        save("display",w.monitor_selector)
    page["outputs"]=w.monitors
    page["liveAreas"]=[list(out.area) if (out:=w.output_info(m)) else None for m in w.monitors] if hasattr(w,"output_info") else []
    page["saved"]=w.store.get_string("positions")
    page["draft"]=w.draft.get("positions")
    editor=getattr(w,"layout_editor",None)
    if editor:
        p=editor.preview
        for k,widget in (("done",editor.done),("dismiss",editor.cancel),("automatic",editor.reset),
                         ("canvas",p),("pick",editor.picker),*editor.controls.items()):
            save("edit/"+k,widget)
        page.update(editor=dict(points=editor.points,hits=p.hits,view=p.viewbox,area=getattr(p,"area",None),
            selected=editor.selected,ids=list(editor.available),focus=p.has_focus(),
            dirty=editor.done.get_sensitive(),locked=not editor.can_move(),size=[p.get_width(),p.get_height()]))
    (lab/"tour-view.json").write_text(json.dumps(page))
    flag.unlink()
    return True
GLib.timeout_add(45,inspect)
GLib.timeout_add_seconds(70,lambda *_:app.quit())
sys.exit(app.run([sys.argv[0],"--page=home"]))
