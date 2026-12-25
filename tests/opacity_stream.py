#!/usr/bin/python3
"""Lossless GStreamer clip with transparency changing on the last texel.
Check the regular protocol, compositor extension and actual mmap acknowledgement.
"""
from pathlib import Path
import hashlib,json,mmap,os,struct,subprocess,sys,tempfile
root=Path(__file__).resolve().parents[1]
binary=root/'build/desktop-widgets-next@local/dw-media'
header=struct.Struct('<4sIII')
W,H=320,180
SIZE=W*H*4
def frames():
    for i,a in enumerate([255,254,255,0,255,253,255,127,0,255]):
        yield bytes((20+i,68,181,255))*(W*H-1)+bytes((71,97,180,a))
def exercise(folder):
    raw=list(frames())
    path=folder/'alpha.mov'
    task=['gst-launch-1.0','-q','fdsrc','fd=0','!','rawvideoparse','format=rgba',f'width={W}',f'height={H}',
          'framerate=10/1','!','pngenc','!','qtmux','!','filesink',f'location={path}']
    subprocess.run(task,input=b''.join(raw),check=True,timeout=20)
    cmd=[binary,'--mode','live','--uri',path.as_uri(),'--fps','30','--max-width',str(W),'--no-loop','--muted']
    output=subprocess.check_output(cmd,timeout=10)
    assert output==b''.join(header.pack(b'DWF1',W,H,SIZE)+f for f in raw)
    plane=folder/'pixels'
    fd=os.open(plane,os.O_RDWR|os.O_CREAT|os.O_EXCL,0o600)
    os.ftruncate(fd,3840*2160*4)
    labels=[]
    with os.fdopen(fd,'rb+') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mapped:
        with subprocess.Popen(cmd+['--frame-file',plane,'--opaque-hint'],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
            try:
                for frame in raw:
                    sig,w,h,n=header.unpack(p.stdout.read(header.size))
                    assert sig==(b'DWO1' if frame[-1]==255 else b'DWF1'),(frame[-1],sig)
                    assert (w,h,n)==(W,H,SIZE) and mapped[:SIZE]==frame
                    labels.append([frame[-1],sig.decode()])
                    p.stdin.write(b'1');p.stdin.flush()
                p.wait(timeout=7)
                assert not p.returncode and not p.stdout.read()
            finally:
                if p.poll() is None:p.kill()
    return dict(format='RGBA / PNG in MOV / 10 Hz',frames=len(labels),tags=labels,
                rgbaSha256=hashlib.sha256(b''.join(raw)).hexdigest(),baselineExact=True,mappedExact=True)
if __name__=='__main__':
    with tempfile.TemporaryDirectory() as folder:
        os.environ['GST_REGISTRY']=folder+'/gst-registry.bin'
        print(json.dumps(exercise(Path(folder))))
