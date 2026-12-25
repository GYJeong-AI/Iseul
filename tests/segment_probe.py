#!/usr/bin/python3
"""Observe GTK input, allocations and frames. --dense selects the isolated clip control."""
import sys,os,json
from pathlib import Path
root=Path(sys.argv[1])
lab=Path(os.environ['DWN_LAB'])
assert str(root).startswith(str(lab/'data/gnome-shell/extensions/'))
assert os.environ['XDG_RUNTIME_DIR']==str(lab/'runtime')
sys.path.insert(0,str(root/'studio'))
from main import App,GLib,Gtk,Gdk
app=App()
dest=lab/'result'
trace={'frames':[],'events':[]}
def now():
    return GLib.get_monotonic_time()/1e3

if os.getenv('DWN_DENSE') and os.getenv('DWN_CASE')=='tabs_rate':
    # Test the cost of reusing a second texture at full resolution. The
    # selected control stays live, but other animations would be frozen.
    # Run on an isolated fixture only. Never ship or time as normal operation.
    import main
    from controls import Graphene,raster
    assert Path.home()==lab/'user' and os.environ['WAYLAND_DISPLAY']=='next-lab'
    trace['experiment']={'regions':0,'capture':[],'skipped':0}
    class ClipControl(main.BrightnessTransition):
        frozen=None
        def stop(self,*_):
            self.frozen=None
            return super().stop()
        def fade(self,image):
            self.frozen=None
            super().fade(image)
        def do_snapshot(self,snap):
            stats=trace['experiment']
            if self.layer is None or not self.get_mapped():
                return Gtk.Overlay.do_snapshot(self,snap)
            bar=self.get_root().controls.get('theme-color-mode')
            ok,r=bar.compute_bounds(self)
            w=self.get_width()
            h=self.get_height()
            child=self.get_child()
            if self.frozen is None:
                start=now()
                self.frozen=raster(self,w,h,lambda s:self.snapshot_child(child,s))
                stats['capture'].append(now()-start)
            x,y,dx,dy=round(r.get_x())-12,round(r.get_y())-12,round(r.get_width())+24,round(r.get_height())+24
            if not ok or x<0 or y<0 or x+dx>w or y+dy>h or not self.frozen:
                stats['skipped']+=1
                return Gtk.Overlay.do_snapshot(self,snap)
            for box in [(0,0,w,y),(0,y+dy,w,h-y-dy),(0,y,x,dy),(x+dx,y,w-x-dx,dy)]:
                snap.push_clip(Graphene.Rect().init(*box))
                self.frozen.snapshot(snap,w,h)
                snap.pop()
            snap.push_clip(Graphene.Rect().init(x,y,dx,dy))
            self.snapshot_child(child,snap)
            snap.pop()
            self.snapshot_child(self.layer,snap)
            stats['regions']+=1
    main.BrightnessTransition=ClipControl

def record():
    w=app.get_active_window()
    bar=w.controls['theme-color-mode']
    trace['calls']=[]
    trace['renderer']=type(w.get_renderer()).__name__
    trace['refresh_mhz']=[m.get_refresh_rate() for m in w.get_display().get_monitors()]
    trace['textures']=[]
    def timed(obj,name):
        method=getattr(obj,name)
        def run(*args,**kw):
            start=now()
            result=method(*args,**kw)
            if name=='capture':trace['textures'].append(type(result).__name__)
            trace['calls'].append([name,start,now()-start])
            return result
        setattr(obj,name,run)
    if os.getenv('DWN_DETAIL'):
        for name in ('changed','state_controls','follow_system','material','update_buttons'):
            timed(w,name)
        if w.preview: timed(w.preview,'compose')
        if hasattr(w,'brightness'):
            timed(w.brightness,'capture')
            timed(w.brightness,'fade')
        if hasattr(w,'palette'):timed(w.palette,'set')
        if os.getenv('DWN_NAMES'):
            for name in ('render','wall','glass','card','text','topbar','dock','dimensions','icon'):
                timed(w.preview,name)
            for name in ('labels','step'):timed(bar,name)
            timed(w.style,'set_color_scheme')
    def rect(child):
        ok,r=child.compute_bounds(w)
        return [round(r.get_x()),round(r.get_y()),round(r.get_width()),round(r.get_height())] if ok else None
    trace.update(buttons=[rect(b) for b in bar.buttons],values=bar.values,size=[w.get_width(),w.get_height()],
        surface=[w.get_surface().get_width(),w.get_surface().get_height()],origin=list(w.get_surface_transform()),
        rect=rect(bar),current=w.draft.get('theme-color-mode'))
    clock=w.get_frame_clock()
    def observe(_):
        if not bar.get_mapped(): return
        overlay=getattr(getattr(w,'brightness',None),'layer',None)
        trace['frames'].append(dict(ms=now(),scheduled=clock.get_frame_time()/1000,frame=clock.get_frame_counter(),target=bar.target,p=bar.p,v=bar.v,
            appMode=w.draft.get('app-color-mode'),dark=w.app_dark() if hasattr(w,'app_dark') else w.style.get_dark(),native_dark=w.style.get_dark(),reduced=bool(w.reduced()),
            retained=[overlay.get_opacity(),rect(overlay)] if overlay is not None else None,
            ring=bar.ring,active=bool(bar.tick),open=getattr(bar,'opening',0),value=w.draft.get('theme-color-mode')))
    clock_id=clock.connect_after('after-paint',observe)
    def capture(_,press,x,y):
        trace['events'].append([now(),press,x,y])
    observer=Gtk.GestureClick(button=1)
    observer.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
    observer.connect('pressed',lambda c,n,x,y:capture(c,'press',x,y))
    observer.connect('released',lambda c,n,x,y:capture(c,'release',x,y))
    w.add_controller(observer)
    def done():
        if not (lab/'stop-probe').exists(): return True
        clock.disconnect(clock_id)
        trace['end']=w.draft.get('theme-color-mode')
        (dest/'segment-trace.json').write_text(json.dumps(trace,indent=2))
        w.cancel()
        w.close()
        return False
    (dest/'segment-start.json').write_text(json.dumps(trace,indent=2))
    GLib.timeout_add(120,done)
    return False

app.connect_after('activate',lambda *_:GLib.timeout_add(1100,record))
GLib.timeout_add_seconds(38,lambda *_:app.quit())
sys.exit(app.run([sys.argv[0],'--page=home']))
