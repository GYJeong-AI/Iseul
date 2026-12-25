"""Observe a GTK client driven only by a private Mutter pointer.
The timestamps are from GLib's system monotonic clock in both processes.
"""
from gi.repository import GLib

NAMES=('glass-radius','glass-blur','glass-tint','glass-refraction','transparency')
def now():return GLib.get_monotonic_time()/1000

class Trace:
    def __init__(self,w):
        self.window=w
        self.clock=w.get_frame_clock()
        self.preview=w.preview
        self.last=self.preview.image
        self.events=[]
        self.frames=[]
        self.times=[]
        self.ranges={}
        self.connections=[]
        def hook(obj,name,handler):
            self.connections.append((obj,obj.connect_after(name,handler)))
        self.ctrl={}
        for name in NAMES:
            adj=w.controls['common-'+name].get_adjustment()
            self.ctrl[name]=adj
            self.ranges[name]=[adj.get_lower(),adj.get_upper(),adj.get_value()]
            hook(adj,'value-changed',lambda a,key=name:self.events.append([now(),key,a.get_value()]))
        hook(self.clock,'before-paint',self.before)
        hook(self.clock,'after-paint',self.after)
        self.start=None

    def before(self,clock):
        self.start=now()

    def after(self,clock):
        at=now()
        frame=clock.get_frame_counter()
        image=self.preview.image
        updated=image is not None and image is not self.last
        self.last=image
        renderer=getattr(self.window,'renderer',None)
        ready=bool(self.preview.render_key is not None and image is not None and
                   (not renderer or not (renderer.busy or renderer.pending)))
        self.frames.append([at,frame,self.start,updated,[a.get_value() for a in self.ctrl.values()],ready])
        self.start=None
        # Hold bounded timing records only for this short, isolated run.
        self.times.append(clock.get_current_timings())

    def finish(self):
        for obj,token in self.connections:obj.disconnect(token)
        self.connections.clear()
        times=[]
        for item in self.times:
            if not item or not item.get_complete():continue
            presented=item.get_presentation_time()
            if presented>0:times.append([item.get_frame_counter(),presented/1000])
        w=self.window
        renderer=getattr(w,'renderer',None)
        return dict(frames=self.frames,events=self.events,presented=times,ranges=self.ranges,
                    renderer=type(w.get_renderer()).__name__,hz=w.get_display().get_monitors().get_item(0).get_refresh_rate()/1000,
                    finished=bool(self.preview.render_key is not None and self.preview.image is not None and
                                 (not renderer or not (renderer.busy or renderer.pending))),
                    final={k:a.get_value() for k,a in self.ctrl.items()},keys=list(self.ctrl))
