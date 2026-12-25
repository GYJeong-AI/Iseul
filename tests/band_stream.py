#!/usr/bin/python3
"""Lossless frame deltas, transparent carry, first/last row, sparse and full-frame fallback."""
import hashlib
import json
import mmap
import os
from pathlib import Path
import subprocess
import tempfile
from opacity_stream import binary, header, W, H, SIZE

def movie():
    current = bytearray([63, 28, 92, 255]*(W*H))
    yield b'DWO1', 0, 0, bytes(current)
    for i, (y, n, a, expected) in enumerate([
        (0,1,255,b'DWR1'),(H-1,1,255,b'DWR1'),(H-22,22,255,b'DWR1'),
        (33,23,255,b'DWO1'),(20,1,253,b'DWF1'),(140,1,255,b'DWF1'),
        (20,1,255,b'DWO1'),(40,5,255,b'DWR1'),(0,H,255,b'DWO1'),
        (100,1,255,b'DWR1')
    ]):
        for row in range(y, y+n):
            offset = 4*((row+1)*W-1)
            current[offset:offset+4]=bytes((i,51,237,a))
        yield expected, y, n, bytes(current)

def check(folder):
    path = folder/'regions.mov'
    frames = list(movie())
    task = ['gst-launch-1.0','-q','fdsrc','fd=0','!','rawvideoparse','format=rgba',
            f'width={W}', f'height={H}', 'framerate=10/1','!','pngenc','!','qtmux',
            '!','filesink',f'location={path}']
    raw = b''.join(f[3] for f in frames)
    subprocess.run(task, input=raw, check=True, timeout=20)
    plane=folder/'pixels'
    cmd=[binary,'--mode','live','--uri',path.as_uri(),'--fps','30','--max-width',str(W),
         '--no-loop','--muted','--opaque-hint','--regions','--frame-file',plane]
    results=[]
    fd=os.open(plane,os.O_RDWR|os.O_CREAT|os.O_EXCL,0o600)
    os.ftruncate(fd,3840*2160*4)
    reconstructed=bytearray(SIZE)
    with os.fdopen(fd,'rb+') as f,mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ) as mapped:
        with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
            try:
                for expected,y,rows,content in frames:
                    tag,w,h,n=header.unpack(p.stdout.read(header.size))
                    assert tag==expected and n==SIZE,(tag,expected)
                    if tag==b'DWR1':
                        start, count = w>>16, h>>16
                        assert (start,count)==(y,rows)
                        w,h=w&65535,h&65535
                        mask=slice(start*W*4,(start+count)*W*4)
                        reconstructed[mask]=mapped[mask]
                    else:
                        reconstructed[:]=mapped[:n]
                    assert (w,h)==(W,H) and reconstructed==mapped[:SIZE]==content
                    results.append(dict(tag=tag.decode(),y=y,rows=rows))
                    p.stdin.write(b'1')
                    p.stdin.flush()
                assert p.wait(timeout=7)==0 and not p.stdout.read()
            finally:
                if p.poll() is None:p.kill()
    return dict(changes=results,rgbaSha256=hashlib.sha256(raw).hexdigest(),exact=True)

if __name__=='__main__':
    with tempfile.TemporaryDirectory() as root:
        os.environ['GST_REGISTRY']=root+'/registry.bin'
        print(json.dumps(check(Path(root))))
