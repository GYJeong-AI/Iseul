"""Bounded native pixel operations. Typed Cairo surfaces only."""
import ctypes
from workspace import ROOT

native=ctypes.CDLL(str(ROOT/"studio/optics.so"))
native.dwn_premultiply.argtypes=[ctypes.c_void_p,ctypes.c_size_t]
native.dwn_premultiply.restype=ctypes.c_int

def prepare_frame(pixels):
    if not isinstance(pixels,bytearray) or not pixels:raise ValueError("Empty frame")
    if not native.dwn_premultiply(ctypes.addressof(ctypes.c_char.from_buffer(pixels)),len(pixels)):
        raise ValueError("Invalid RGBA frame")

native.dwn_render.argtypes=[ctypes.c_void_p]+[ctypes.c_int]*7+[ctypes.c_float]*6+[ctypes.c_int]*3
native.dwn_render.restype=ctypes.c_int
native.dwn_tile_size.argtypes=[ctypes.c_int,ctypes.c_int]
native.dwn_tile_size.restype=ctypes.c_size_t
native.dwn_render_cached.argtypes=native.dwn_render.argtypes+[ctypes.c_void_p,ctypes.c_size_t]
native.dwn_render_cached.restype=ctypes.c_int
native.dwn_loupe.argtypes=[ctypes.c_void_p]*2+[ctypes.c_int]*3+[ctypes.c_float]*6
native.dwn_loupe.restype=ctypes.c_int

def warp(source,out,box,scale,lift):
    if (source.get_width()!=out.get_width() or source.get_height()!=out.get_height() or
        source.get_stride()!=out.get_stride()):
        raise ValueError("Mismatched renderer surfaces")
    source.flush()
    out.flush()
    a,b=source.get_data(),out.get_data()
    ok=native.dwn_loupe(ctypes.addressof(ctypes.c_char.from_buffer(a)),ctypes.addressof(ctypes.c_char.from_buffer(b)),
          out.get_width(),out.get_height(),out.get_stride(),*(v*scale for v in box),scale,lift)
    del a,b
    out.mark_dirty()
    return ok

native.dwn_ink.argtypes=[ctypes.c_void_p]+[ctypes.c_int]*5+[ctypes.c_void_p]*2+[ctypes.c_int]*3
native.dwn_ink.restype=ctypes.c_int

def apply_ink(target,planes):
    x,y,black,white=planes
    if black.get_width()!=white.get_width() or black.get_height()!=white.get_height() or black.get_stride()!=white.get_stride():
        raise ValueError("Inconsistent preview layers")
    surfaces=(target,black,white)
    for surface in surfaces:surface.flush()
    buffers=[s.get_data() for s in surfaces]
    image,b,w=(ctypes.addressof(ctypes.c_char.from_buffer(buf)) for buf in buffers)
    result=native.dwn_ink(image,target.get_width(),target.get_height(),target.get_stride(),x,y,
                          b,w,black.get_width(),black.get_height(),black.get_stride())
    del buffers
    target.mark_dirty()
    return result
