"""Optional read-only NVIDIA libraries and device nodes for the private
Firefox process only. No login display, /dev/nvidia-modeset or audio.
The profile bridge keeps the default software-only mount namespace.
"""
from pathlib import Path
import re


def graphics_args():
    args=['--unsetenv','LIBGL_ALWAYS_SOFTWARE']
    dev=next((p for p in sorted(Path('/sys/class/drm').glob('renderD*'))
              if (p/'device/vendor').read_text().strip()=='0x10de'),None)
    if dev is None or not re.fullmatch('renderD[0-9]+',dev.name):
        raise ValueError('NVIDIA render node required')
    for node in ('/dev/dri/'+dev.name,'/dev/nvidiactl','/dev/nvidia0'):
        if not Path(node).is_char_device():
            raise ValueError('No '+node)
        args+=['--dev-bind',node,node]
    # The Wayland EGL driver needs both nodes for the same GPU. No
    # modesetting commands, connections to the real display or extra rights.
    card=next(p for p in dev.resolve().parent.iterdir() if re.fullmatch('card[0-9]+',p.name))
    args+=['--dev-bind','/dev/dri/'+card.name,'/dev/dri/'+card.name]
    lib=Path('/usr/lib/x86_64-linux-gnu')
    target='/tmp/iseul-driver'
    for mask in ['libEGL_nvidia.so.0','libGLESv2_nvidia.so.2','libGLX_nvidia.so.0',
                 'libnvidia-glsi.so.*','libnvidia-glcore.so.*','libnvidia-eglcore.so.*',
                 'libnvidia-tls.so.*',
                 'libnvidia-gpucomp.so.*','libnvidia-glvkspirv.so.*','libnvidia-allocator.so.1',
                 'libnvidia-egl-gbm.so.1','libnvidia-egl-wayland.so.1']:
        for path in lib.glob(mask):
            real=path.resolve(strict=True)
            if real.parent!=lib.resolve() or not real.is_file():
                raise ValueError('Unexpected NVIDIA library tree')
            args+=['--ro-bind',str(real),target+'/'+path.name]
    configs=[]
    for file in ['/usr/share/glvnd/egl_vendor.d/10_nvidia.json',
                 '/usr/share/egl/egl_external_platform.d/10_nvidia_wayland.json',
                 '/usr/share/egl/egl_external_platform.d/15_nvidia_gbm.json']:
        configs.append(target+'/'+Path(file).name)
        args+=['--ro-bind',file,configs[-1]]
    args+=['--setenv','__EGL_VENDOR_LIBRARY_FILENAMES',configs[0],
           '--setenv','__EGL_EXTERNAL_PLATFORM_CONFIG_FILENAMES',':'.join(configs[1:])]
    args+=['--ro-bind',str((lib/'gbm/nvidia-drm_gbm.so').resolve(strict=True)),
           target+'/gbm/nvidia-drm_gbm.so','--setenv','GBM_BACKENDS_PATH',target+'/gbm',
           '--setenv','LD_LIBRARY_PATH',target]
    return args
