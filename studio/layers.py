"""Re-render just the material of a static preview, outside GTK's frame clock.

All geometry, theme values and text are resolved on the UI thread. A worker
only receives Cairo image planes, immutable settings, and a plain bitmap.
Compositing order matters when a widget is partially under a different card.
"""
import cairo
import ctypes
import math
from weakref import ref
from gi.repository import Gio
from contrast import sample
from controls import rounded
from optics_binding import native,apply_ink
from workspace import WIDGETS

# Total payload, including the wallpaper, foreground endpoints and any
# lazily allocated optical tiles. UI objects never cross the thread boundary.
MAX_LAYER_BYTES=12*1024*1024

def plate(image,values,tile=None):
    image.flush()
    pixels=image.get_data()
    args=(ctypes.addressof(ctypes.c_char.from_buffer(pixels)),image.get_width(),
          image.get_height(),image.get_stride(),*values)
    if tile is None:
        result=native.dwn_render(*args)
    else:
        result=native.dwn_render_cached(*args,ctypes.addressof(ctypes.c_char.from_buffer(tile)),len(tile))
    del pixels
    image.mark_dirty()
    return result

def blank(w,h,scale):
    image=cairo.ImageSurface(cairo.FORMAT_ARGB32,w*scale,h*scale)
    image.set_device_scale(scale,scale)
    return image

def framed(image,width,height,scale,viewbox,dark,soft):
    left,top,vw,vh=viewbox
    final=blank(width,height,scale)
    c=cairo.Context(final)
    c.set_source_rgb(*((.074,.085,.10) if dark else (.894,.907,.925)))
    c.paint()
    if soft:
        # Low-frequency colour only in the gutters. The actual display is
        # always at the full device resolution.
        palette=cairo.ImageSurface(cairo.FORMAT_RGB24,10,8)
        field=cairo.Context(palette)
        field.scale(10/vw,8/vh)
        field.set_source_surface(image)
        field.get_source().set_filter(cairo.FILTER_GOOD)
        field.paint()
        c.save()
        c.scale(width/10,height/8)
        c.set_source_surface(palette)
        c.get_source().set_extend(cairo.EXTEND_PAD)
        c.get_source().set_filter(cairo.FILTER_BILINEAR)
        c.paint_with_alpha(.24 if dark else .34)
        c.restore()
        for i in range(6,0,-1):
            c.set_source_rgba(.015,.032,.058,.008*(7-i))
            rounded(c,left-i/2,top+2-i/2,vw+i,vh+i,10+i/2)
            c.fill()
    rounded(c,left,top,vw,vh,10)
    c.clip()
    c.set_source_surface(image,left,top)
    c.paint()
    return final

class Layers:
    """One scene with immutable geometry and a private, serial worker cache."""
    def __init__(self,image,scale,frame):
        self.frame=frame
        self.scale=scale
        self.width,self.height=image.get_width(),image.get_height()
        self.stride=image.get_stride()
        image.flush()
        self.base=bytes(image.get_data())
        self.layers=[]
        self.values={}
        self.dark={}
        self.ink={}
        self.bytes=len(self.base)
        self.tiles=None

    def record(self,image,k,xy,factor,role):
        # Cairo's tee paints the normal onscreen result as well as a tight
        # foreground copy for each endpoint, with identical device origins.
        x,y,w,h=xy
        s=self.scale
        l,t=max(0,math.floor(x*s)-6),max(0,math.floor(y*s)-6)
        r,b=min(self.width,math.ceil((x+w)*s)+6),min(self.height,math.ceil((y+h)*s)+6)
        self.bytes+=(r-l)*(b-t)*8
        if r<=l or b<=t or self.bytes>MAX_LAYER_BYTES:return None
        def endpoint(value):
            fg=cairo.ImageSurface(cairo.FORMAT_ARGB32,r-l,b-t)
            fg.set_device_scale(s,s)
            fg.set_device_offset(-l,-t)
            c=cairo.Context(fg)
            c.set_source_rgb(value,value,value)
            c.paint()
            return fg
        black,white=endpoint(0),endpoint(1)
        self.layers.append((k,xy,factor,role,(l,t,black,white)))
        tee=cairo.TeeSurface(image)
        tee.add(black)
        tee.add(white)
        return cairo.Context(tee)

    def parameters(self,canvas,key):
        # All non-material changes discard the scene. During a slider gesture
        # only the affected effective values (per component) need rereading.
        read=canvas.get
        suffix=key.partition('-')[2]
        for k in dict.fromkeys(layer[0] for layer in self.layers):
            self.values[k+'-'+suffix]=read(k+'-'+suffix)
            if k not in self.dark:
                self.dark[k]=canvas.win.dark(k)
                if k in WIDGETS:self.ink[k]=canvas.ink(k)
        def get(k):
            if k not in self.values:self.values[k]=read(k)
            return self.values[k]
        return tuple((canvas.optics(k,xy,factor,role,get,self.dark[k]),
                    self.ink[k] if k in WIDGETS and (get(k+'-text-color')!='auto'
                                  or get(k+'-transparency')) else None)
                    for k,xy,factor,role,_ in self.layers)

    def _prepare_tiles(self,params):
        # Never make the UI thread allocate these buffers. A fresh scene
        # invalidates all tiles, including those of the previous scale.
        self.tiles=[]
        for values,_ in params:
            size=native.dwn_tile_size(values[2],values[3])
            tile=None
            if size and self.bytes+size<=MAX_LAYER_BYTES:
                try:
                    tile=bytearray(size)
                    self.bytes+=size
                except MemoryError:
                    pass  # Plain full rendering is still available.
            self.tiles.append(tile)

    def compose(self,params):
        if self.tiles is None:self._prepare_tiles(params)
        data=bytearray(self.base)
        image=cairo.ImageSurface.create_for_data(data,cairo.FORMAT_ARGB32,self.width,self.height,self.stride)
        image.set_device_scale(self.scale,self.scale)
        warning=None
        for (k,xy,_,_,fg),(values,ink),tile in zip(self.layers,params,self.tiles):
            if not plate(image,values,tile):return None
            if ink:
                ratio=sample(image,xy,self.scale,ink)
                if ratio is not None and ratio<4.5 and (not warning or ratio<warning[0]):
                    warning=(int(100*ratio)/100,k)
            if not apply_ink(image,fg):return None
        return (framed(image,*self.frame) if self.frame else image),warning

class Renderer:
    """One active job, one replaceable request, no worker holding GTK objects."""
    def __init__(self):
        self.busy=False
        self.pending=None

    def submit(self,preview,key):
        scene=preview.layers
        self.pending=ref(preview),scene,scene.parameters(preview,key)
        if not self.busy:self.start()

    def start(self):
        owner,scene,params=self.pending
        self.pending=None
        self.busy=True
        result=None
        def render(task,*_):
            nonlocal result
            try:
                result=scene.compose(params)
            except (cairo.Error,MemoryError,ValueError):
                # Fall back to the ordinary full paint on this canvas.
                result=None
            finally:
                task.return_boolean(True)
        def deliver(_object,task,_user):
            self.busy=False
            task.propagate_boolean()
            preview=owner()
            if preview and preview.layers is scene and preview.get_mapped():
                preview.completed(result)
            if self.pending:
                widget,next_scene,_=self.pending
                if widget() and widget().layers is next_scene:self.start()
                else:self.pending=None
        Gio.Task.new(None,None,deliver,None).run_in_thread(render)

