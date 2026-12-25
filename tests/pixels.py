#!/usr/bin/python3
"""Compare every 8-bit opacity against GDK and the optimized optical pass
against the unoptimized path of the same optical model. All buffers are synthetic and private."""
from pathlib import Path
import sys,random,json,ctypes,cairo,gi,subprocess,tempfile,warnings
gi.require_version("Gdk","4.0")
gi.require_version("GdkPixbuf","2.0")
from gi.repository import Gdk,GdkPixbuf,GLib
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"build/desktop-widgets-next@local/studio"))
from optics_binding import native,prepare_frame

def conversion():
    width=height=256
    stride=width*4
    original=bytearray(c for a in range(256) for v in range(256) for c in (v,255-v,(v*17)%256,a))
    image=GdkPixbuf.Pixbuf.new_from_bytes(GLib.Bytes.new(bytes(original)),GdkPixbuf.Colorspace.RGB,
                                        True,8,width,height,stride)
    reference=cairo.ImageSurface(cairo.FORMAT_ARGB32,width,height)
    c=cairo.Context(reference)
    with warnings.catch_warnings():
        # GDK 4.14 reference transform, never invoked by the new media path.
        warnings.simplefilter("ignore",DeprecationWarning)
        Gdk.cairo_set_source_pixbuf(c,image,0,0)
    c.paint()
    reference.flush()
    expected=bytes(reference.get_data())
    prepare_frame(original)
    different=sum(a!=b for a,b in zip(original,expected))
    assert not different,different
    for size in [0,1,2,3,5,9]:
        try:prepare_frame(bytearray(size))
        except ValueError:pass
        else:raise AssertionError("unexpected length "+str(size))
    return {"pixels":width*height,"channels_different":different,"invalid_buffers":6}

def reference():
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/"reference.so"
        subprocess.run(["cc","-O3","-fno-math-errno","-Wall","-Wextra","-Werror","-DDWN_REFERENCE",
            "-fPIC","-shared","-o",str(path),str(ROOT/"studio/optics.c"),"-lm"],check=True)
        old=ctypes.CDLL(str(path))
    old.dwn_render.argtypes=native.dwn_render.argtypes
    old.dwn_render.restype=ctypes.c_int
    return old

def optical(old):
    rng=random.Random(450)
    dim=200
    bg=rng.randbytes(dim*dim*4)
    cases=0
    amount=0
    for i in range(220):
        w=rng.randint(1,dim)
        h=rng.randint(1,dim)
        left,top=rng.randint(0,dim-w),rng.randint(0,dim-h)
        params=(dim,dim,dim*4,left,top,w,h,rng.choice((0.,7.,12.,18.,64.)),rng.choice((.18,.5,1.,1.25,1.8,2.,3.)),
            rng.choice((0.,.88,1.,1.53)),rng.choice((0.,.8,2.,3.5,16.,32.,96.,512.)),
            rng.choice((0.,.19,.48,.8,1.)),rng.choice((0.,.36,.83,1.)),i%2,(i//2)%2,(i//4)%3)
        buffers=[]
        for worker in old,native:
            out=bytearray(bg)
            assert worker.dwn_render(ctypes.addressof(ctypes.c_char.from_buffer(out)),*params)==1
            buffers.append(out)
        assert buffers[0]==buffers[1],(i,params,sum(a!=b for a,b in zip(*buffers)))
        cases+=1
        amount+=w*h
    return {"cases":cases,"pixels":amount,"channels_different":0}

def cached(old):
    # Change one parameter at a time. These include non-integral radii,
    # near-zero scales, short strips, overlays and edge-clamped kernels.
    rng=random.Random(33381)
    cases=amount=0
    for i in range(113):
        w,h=rng.randrange(1,229),rng.randrange(1,177)
        W,H=w+13,h+5
        bg=bytearray(rng.randbytes(W*H*4))
        size=native.dwn_tile_size(w,h)
        assert size
        tile=ctypes.create_string_buffer(size)
        scale=rng.choice([.125,.51,1.,1.25,1.5,1.75,2.,3.,rng.uniform(.01,10)])
        rest=[scale,rng.uniform(0,2),rng.choice([0.,.29,2.,19.,512.]),rng.random(),
              rng.choice([1.,0.,rng.random()]),i%2,int(i%4!=0),i%3]
        for j in range(35):
            if j<22 and j%6!=1:
                radius=rng.choice([0.,rng.randrange(48)*scale,rng.uniform(0,.9),
                                   rng.uniform(0,32),rng.uniform(30,120)])
            if j==5:rest[1]=rng.random()*2
            if j==8:rest[3]=rng.random()
            if j==11:rest[2]=rng.random()*30
            if j==13:bg[(2*W+6)*4+(i%3)]^=31
            if j==15:rest[0]=rng.uniform(.4,2.1)
            if j==17:rest[4]=.25
            if j==18:rest[-1]=(rest[-1]+2)%3
            if j==20:rest[5]=1-rest[5]
            # Reuse the rim across shading, background and kernel changes,
            # including narrow strips whose map cannot hold every edge.
            if j==22:
                radius=rng.uniform(.1,39)
                rest[6:]=[1,2]
            if j>=23:rest[1]=rng.uniform(0,2)
            if j==25:bg[(W*3+6)*4+i%3]^=71
            if j==28:rest[2]=rng.uniform(0,18)
            if j>=29:rest[3]=rng.random()
            if j>=30:rest[4]=rng.random()
            if j==31:rest[0]=min(16.,rest[0]*2)
            if j==32:rest[6]=0
            if j==33:rest[7]=0
            if j==34:rest[7]=1
            params=(W,H,W*4,6,2,w,h,radius,*rest)
            a=ctypes.create_string_buffer(bytes(bg),len(bg))
            b=ctypes.create_string_buffer(bytes(bg),len(bg))
            assert old.dwn_render(a,*params)
            assert native.dwn_render_cached(b,*params,tile,size)
            assert a.raw==b.raw,(i,j,params)
            cases+=1
            amount+=w*h
    return {"cases":cases,"pixels":amount,"channels_different":0}

if __name__=="__main__":
    old=reference()
    print(json.dumps({"conversion":conversion(),"optics":optical(old),"cached":cached(old)},indent=2))
