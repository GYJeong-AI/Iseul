#!/usr/bin/python3
"""Decoder-only ABBA. No GNOME session, no writes to profiles, only synthetic files."""
import hashlib,json,os,resource,statistics,struct,subprocess,sys,tempfile,time
from pathlib import Path
from PIL import Image,ImageDraw

ROOT=Path(__file__).resolve().parents[1]
OLD=ROOT.parent/"background/wallpaper/worker.py"
NEW=ROOT/"platform/wallpaper/worker.py"
def run(path,width,height,old=False):
    args=[sys.executable,"-B",str(OLD if old else NEW),"--mode","image",
          "--uri",path.as_uri(),"--max-width",str(width)]
    if not old and height: args+=["--target-height",str(height)]
    t0=time.monotonic()
    c0=resource.getrusage(resource.RUSAGE_CHILDREN)
    result=subprocess.run(args,capture_output=True,timeout=30)
    duration=(time.monotonic()-t0)*1000
    c1=resource.getrusage(resource.RUSAGE_CHILDREN)
    cpu=(c1.ru_utime+c1.ru_stime-c0.ru_utime-c0.ru_stime)*1000
    if result.returncode: raise RuntimeError(result.stderr.decode()[-1200:])
    frame=result.stdout
    magic,w,h,n=struct.unpack("<4sIII",frame[:16])
    assert magic==b"DWF1" and n==w*h*4==len(frame)-16 and w*h<=8294400
    rec={"worker":"v41" if old else "next","cpuMs":round(cpu,2),"timeMs":round(duration,2),
         "frame":[w,h],"bytes":n,"rgba":hashlib.sha256(frame[16:]).hexdigest()}
    return rec,Image.frombytes("RGBA",(w,h),frame[16:])

def main():
    report={}
    with tempfile.TemporaryDirectory(prefix="dwn-photo-") as tmp:
        path=Path(tmp)/"portrait.jpg"
        im=Image.new("RGB",(600,400),"#cc3725")
        ImageDraw.Draw(im).rectangle((0,0,299,399),fill="#0a51dc")
        exif=Image.Exif()
        exif[274]=6
        im.save(path,exif=exif)
        before,im0=run(path,800,1200,True)
        after,im1=run(path,800,1200)
        report["orientation"]=[before,after]
        assert im1.size==(400,600) and im1.getpixel((200,120))[2]>200 and im1.getpixel((200,480))[0]>170,after
        for w,h in [(720,1280),(2160,3840),(5120,1440),(7680,1080),(180,94),(3840,2160)]:
            png=Path(tmp)/"grid.png"
            Image.new("RGB",(w,h),"#5a69d9").save(png)
            result,photo=run(png,max(w,320),max(h,320))
            assert photo.size==(w,h),result
            report[f"{w}x{h}"]=result
        for name,pic,w,h in (("small",ROOT/"resources/shore.png",3360,1890),
                              ("downsample",png,1920,1080)):
            data=[]
            for old in (True,False,False,True)*2:
                result,photo=run(pic,w,h,old)
                data.append(result)
            report[name]={"data":data}
            for key in ("v41","next"):
                group=[r for r in data if r["worker"]==key]
                assert len({r["rgba"] for r in group})==1
                report[name][key]={field:round(statistics.median(r[field] for r in group),2)
                                    for field in ("timeMs","cpuMs","bytes")}
        print(json.dumps(report,indent=2))
if __name__=="__main__": main()
