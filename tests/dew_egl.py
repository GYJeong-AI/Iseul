"""Report EGL initialization inside the synthetic Wayland guest only."""
import ctypes as C
import os
from pathlib import Path

lab=Path(os.environ['DWN_LAB'])
assert Path.home()==lab/'user' and Path(os.environ['XDG_RUNTIME_DIR'])==lab/'runtime'
assert os.environ['WAYLAND_DISPLAY']=='next-lab' and Path(__file__).parent==Path('/tmp/iseul')
assert not Path('/dev/nvidia-modeset').exists()
for i in ['/dev/nvidia0','/dev/nvidiactl',*map(str,Path('/dev/dri').glob('renderD*'))]:
    print(i,os.access(i,os.R_OK|os.W_OK))
for i in ['libEGL_nvidia.so.0','libnvidia-egl-wayland.so.1','libnvidia-egl-gbm.so.1','libnvidia-allocator.so.1']:
    try:
        C.CDLL(i)
        print(i,'OK')
    except OSError as exc:
        print(i,str(exc))
wayland=C.CDLL('libwayland-client.so.0')
wayland.wl_display_connect.restype=C.c_void_p
display=wayland.wl_display_connect(None)
assert display
egl=C.CDLL('libEGL.so.1')
egl.eglGetPlatformDisplay.restype=C.c_void_p
egl.eglQueryString.restype=C.c_char_p
d=C.c_void_p(egl.eglGetPlatformDisplay(0x31D8,C.c_void_p(display),None))
print('Display',bool(d),'error',hex(egl.eglGetError()))
assert d
ok=egl.eglInitialize(d,None,None)
vendor=egl.eglQueryString(d,0x3053)
print('init',ok,hex(egl.eglGetError()),'vendor',vendor)
assert ok and vendor==b'NVIDIA'
egl.eglTerminate(d)
wayland.wl_display_disconnect(C.c_void_p(display))
