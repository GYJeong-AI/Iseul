#!/usr/bin/python3
"""Compile the terminal-only GTK3 module using locally installed public libraries."""
from pathlib import Path
import os,shutil,subprocess,tempfile

def build(source, destination):
    compiler=shutil.which('cc')
    if not compiler: raise RuntimeError('Terminal compact design requires a local C compiler (cc).')
    sdk=os.environ.get('DWN_SDK')
    if sdk:
        arch=subprocess.check_output([compiler,'-dumpmachine'],text=True).strip()
        flags=[f'-I{sdk}/usr/include/glib-2.0',f'-I{sdk}/usr/lib/{arch}/glib-2.0/include',
               '-l:libgio-2.0.so.0','-l:libgmodule-2.0.so.0','-l:libglib-2.0.so.0','-l:libgobject-2.0.so.0']
    else:
        flags=subprocess.check_output(['pkg-config','--cflags','--libs','gio-2.0','gmodule-2.0'],text=True).split()
    destination=Path(destination);destination.parent.mkdir(parents=True,exist_ok=True)
    fd,path=tempfile.mkstemp(prefix='.compact-',suffix='.so',dir=destination.parent);os.close(fd)
    try:
        subprocess.run([compiler,'-shared','-fPIC','-O2','-Wall','-Wextra','-Werror','-o',path,str(source),*flags,'-Wl,-z,relro,-z,now','-l:libgtk-3.so.0','-l:libvte-2.91.so.0'],check=True)
        os.chmod(path,0o644);os.replace(path,destination)
    finally: Path(path).unlink(missing_ok=True)
if __name__=='__main__':
    import sys
    build(Path(__file__).with_name('compact.c'),sys.argv[1])
