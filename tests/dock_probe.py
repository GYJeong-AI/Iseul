#!/usr/bin/python3
"""Capture native system settings changes, never write a live profile."""
import json,os,sys,traceback
from pathlib import Path
base=Path(os.environ['DWN_LAB'])
root=Path(sys.argv[1])
assert root.is_relative_to(base/'data/gnome-shell/extensions')
assert Path.home()==base/'user' and os.getenv('DCONF_PROFILE')==str(base/'config/dwn.profile')
sys.path.insert(0,str(root/'studio'))
from main import App,GLib
from native_dock import Profile,arrange
app=App()
report=dict(rows=[],checks=[])
output=base/'result/dock-settings.json'
flag=base/'dock-mark'

def save():output.write_text(json.dumps(report,ensure_ascii=False,indent=2))
def stop(*args):
    report['error']=''.join(traceback.format_exception(*args))
    print(report['error'],flush=True)
    save()
    app.quit()
sys.excepthook=stop

def ok(test,label):
    if not test:raise AssertionError(label)
    report['checks'].append(label)

def steps():
    w=app.get_active_window()
    ok(w.page=='dock','opened on the dock page')
    shadow={key:w.store.get_value(key).unpack() for key in ('dock-position','dock-icon-size')}
    reads=[]
    w.store.connect('changed',lambda _,key:reads.append(key))
    for side,size,automatic in [('bottom',42,False),('right',20,False),('left',64,True),('top',32,False),
                                ('bottom',56,False)]:
        flag.write_text('set-'+side+str(size))
        while flag.exists():yield 30
        yield 560
        p=w.native_dock.profile
        ok(p.available and (p.side,p.size,p.auto)==(side,size,automatic),'read '+side+str(size))
        label=w.dock_row.get_subtitle()
        ok(str(size)+' px' in label,'visible native size '+side)
        ok(not w.draft.edits,'draft unmodified '+side)
        x,y,a,b=box=w.preview.dock_box
        ok((a<b)==p.vertical,'orientation '+side)
        report['rows'].append(dict(side=side,size=size,label=label,box=box,
            cache=len(w.preview.icons),command=w.native_dock.command))
        save()
        flag.write_text('dock-'+side+str(size))
        while flag.exists():yield 30
        w.navigate('home')
        yield 455
        x,y,a,b=w.preview.hits['dock']
        ox,oy,aw,ah=w.preview.area
        info=w.output_info(w.current_monitor()) if hasattr(w,'output_info') else None
        if automatic and info and w.preview_exact:
            # Reveal previews are overlays. Hiding the native dock reserves
            # no gutter, so it must not push the preview slots either.
            l,t,pw,ph=w.preview.viewbox
            ratio=min(pw/info.width,ph/info.height)
            wx,wy,ww,wh=info.area
            ok(max(abs(v-e) for v,e in zip(w.preview.area,
                (l+wx*ratio,t+wy*ratio,ww*ratio,wh*ratio)))<.1,'native hidden work area '+side)
            ok(w.preview.at(x+a/2,y+b/2)=='dock','revealed dock remains editable '+side)
        else:
            ok(x+a<=ox+.1 or y+b<=oy+.1 or ox+aw<=x+.1 or oy+ah<=y+.1,'dock outside work area '+side)
        if side in ('right','top'):
            flag.write_text('home-'+side)
            while flag.exists():yield 30
        found,extent=w.preview.compute_bounds(w)
        ok(found and w.preview.get_mapped(),'preview target on screen '+side)
        offset=w.get_surface_transform()
        report['rows'][-1]['point']=[offset[0]+extent.get_x()+x+a/2,offset[1]+extent.get_y()+y+b/2]
        save()
        flag.write_text('point')
        while flag.exists():yield 30
        yield 418
        ok(w.page=='dock','pointer opened dock settings '+side+str(size))
    ok(not reads and all(w.store.get_value(k).unpack()==v for k,v in shadow.items()),'no private keys changed')
    from gi.repository import Gtk
    for size in range(16,180,9):
        for name in ['org.gnome.Terminal','org.gnome.Nautilus','org.gnome.Settings']:
            w.preview.icon(Gtk.IconTheme.get_for_display(w.get_display()),name,size)
    ok(len(w.preview.icons)<=14,'cache capped while resizing')
    count=0
    for width,height in [(500,150),(120,128),(900,242),(2180,643),(90,69)]:
        for side in ['left','right','top','bottom']:
            for extended in (False,True):
                for size in (16,24,64,128):
                    p=Profile(True,side,size,apps=True,trash=True,extend=extended)
                    for detail in (False,True):
                        box,ratio,pixels,marks,area=arrange(p,width,height,1.8,16,detail)
                        x,y,a,b=box
                        assert x>=-.001 and y>=15.999 and x+a<=width+.001 and y+b<=height+.001
                        assert len(marks)==7 and all(x-.01<=u<=x+a-pixels+.01 and y-.01<=v<=y+b-pixels+.01 for u,v in marks)
                        count+=1
    report['layouts']=count
    save()
    w.close()

def run(*args):
    seq=steps()
    def step():
        try:GLib.timeout_add(next(seq),step)
        except StopIteration:save()
        except BaseException:stop(*sys.exc_info())
        return False
    GLib.timeout_add(840,step)
app.connect_after('activate',run)
rc=app.run([sys.argv[0],'--page=dock'])
sys.exit(1 if 'error' in report else rc)
