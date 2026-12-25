#!/usr/bin/python3
"""Measure mapped GTK widgets, not nominal CSS sizes, in the private display."""
import json, os, sys, traceback
from pathlib import Path
lab=Path(os.environ['DWN_LAB'])
root=Path(sys.argv[1])
assert root.is_relative_to(lab/'data/gnome-shell/extensions')
assert Path.home()==lab/'user' and os.environ["XDG_RUNTIME_DIR"]==str(lab/"runtime")
sys.path.insert(0,str(root/'studio'))
from main import App, Gtk, GLib, Adw, Pango
from controls import Segments
out=lab/'result'/'alignment.json'
app=App()
results={'layouts':[],'bad':[]}
def bounds(obj,parent):
    ok,r=obj.compute_bounds(parent)
    return [round(v,2) for v in (r.get_x(),r.get_y(),r.get_width(),r.get_height())] if ok else None
def inspect(w,requested):
    row={'page':w.page,'requested':requested,'size':[w.get_width(),w.get_height()],
         'collapsed':w.split.get_collapsed(),'controls':{},'scale':w.get_scale_factor(),
         'search':bounds(w.search,w) if w.split.get_show_sidebar() else None}
    groups={}
    def check(ok,issue):
        if not ok: results['bad'].append([w.page,requested,issue])
    check(not hasattr(w,'brand'),'brand still present')
    if row['search']:
        b=row['search']
        check(b[0]>=0 and b[1]<=18 and b[2]>85,'sidebar search')
    for key,item in w.controls.items():
        if not item.get_mapped() or not isinstance(item,(Segments,Gtk.DropDown)):continue
        box=bounds(item,w)
        if not box:continue
        details=row['controls'][key]=dict(box=box,kind=type(item).__name__)
        check(box[0]>=0 and box[0]+box[2]<=w.get_width()+1,key+' overflow')
        if not isinstance(item,Segments):continue
        cells=details['buttons']=[]
        for button in item.buttons:
            b=bounds(button,item)
            label=button.get_child()
            # GtkButton's origin excludes CSS padding. Express both child
            # and parent in the segment strip's coordinates.
            a=bounds(label,item)
            if not b or not a:continue
            ink=label.get_layout()
            ix,iy=label.get_layout_offsets()
            tw,th=ink.get_pixel_size()
            deviation=[round(a[0]+ix+tw/2-b[0]-b[2]/2,2),round(a[1]+iy+th/2-b[1]-b[3]/2,2)]
            cells.append(dict(b=b,a=a,text=label.get_text(),ink=[tw,th],offset=deviation))
            check(not ink.is_ellipsized() and tw<=a[2]+1 and th<=a[3]+1,key+' cropped')
            check(max(map(abs,deviation))<=1.1,key+' text offset')
        check(bool(cells) and max(c['b'][2] for c in cells)-min(c['b'][2] for c in cells)<=1.1,key+' uneven')
        parent=item.get_ancestor(Adw.PreferencesGroup)
        groups.setdefault(parent,[]).append((key,box))
    for group in groups.values():
        for (ka,a),(kb,b) in zip(group,group[1:]):
            check(abs(a[0]-b[0])<=1 and abs(a[2]-b[2])<=1 and abs(a[3]-b[3])<=1,ka+' / '+kb+' edges')
            check(a[1]+a[3]<=b[1]+1,ka+' overlaps '+kb)
    results['layouts'].append(row)
    out.write_text(json.dumps(results,indent=1,ensure_ascii=False))
def sequence():
    w=app.get_active_window()
    for name in ('home','appearance','wallpaper','terminal'):
        w.navigate(name)
        yield 360
        for width in (1140,915,828,820,600,460,1040):
            w.set_default_size(width,718)
            yield 500
            inspect(w,width)
    w.close()
def schedule(*_):
    iterator=sequence()
    def step():
        try:GLib.timeout_add(next(iterator),step)
        except StopIteration:pass
        except BaseException:
            results['exception']=traceback.format_exc()
            out.write_text(json.dumps(results,indent=1,ensure_ascii=False))
            app.quit()
        return False
    GLib.timeout_add(900,step)
app.connect_after('activate',schedule)
code=app.run([sys.argv[0],'--page=home'])
sys.exit(1 if 'exception' in results else code)
