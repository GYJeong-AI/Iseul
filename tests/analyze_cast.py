#!/usr/bin/python3
"""Lossless lab capture checks. Compare signal phase on the same recorded
frame to avoid treating CPU clock, read-back or encoder latency as refraction."""
from pathlib import Path
import bisect,math,json,statistics,subprocess,sys
from PIL import Image

def load(root,tag):
    return json.loads((root/(tag+".json")).read_bytes())
def q(v,t):
    return round(sorted(v)[int(t*(len(v)-1))],3) if v else None
def stats(v):
    return {"n":len(v),"median":q(v,.5),"p95":q(v,.95),"max":q(v,1)}

def movie(root):
    report=load(root,"cast")
    recorded=report["samples"]
    trace=load(root,"stage-trace")
    events=trace["events"]
    frames=trace["frames"]
    source=root/"stage.mkv"
    probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0","-show_entries",
        "stream=codec_name,pix_fmt,width,height:frame=pts_time","-of","json",source]))
    pixels=probe["streams"][0]
    assert pixels["pix_fmt"]=="gbrp"
    timeline=[1000*float(f["pts_time"]) for f in probe["frames"]]
    assert len(timeline)==len(recorded),(len(timeline),len(recorded))
    delta=[abs(t-(recorded[i][0]-recorded[0][0])) for i,t in enumerate(timeline)]
    assert max(delta)<1.01,max(delta)
    assert all(b>a for a,b in zip(timeline,timeline[1:]))
    offset=min(stop-pts for pts,stop in recorded)
    points=[e["time"] for e in events]
    start=recorded[0][0]+offset
    times=[f["time"] for f in frames]
    ledger=[]
    for i,t in enumerate(timeline):
        moment=start+t
        stage=bisect.bisect_left(times,moment)
        state=min([f for f in frames[max(0,stage-2):stage+2]],key=lambda f:abs(f["time"]-moment))
        ledger.append(dict(index=i,ptsMs=round(t,2),phase=events[max(bisect.bisect_right(points,moment)-1,0)]["action"],
            stageEstimate=state,ageMs=round(moment-state["time"],1)))
    metrics=dict(width=pixels["width"],height=pixels["height"],exposures=len(timeline),paints=len(frames),
        encodedPTSDriftMs=round(max(delta),4),durationMs=round(timeline[-1],2),
        events=[dict(name=e["action"],ms=round(e["time"]-start,2)) for e in events])
    return metrics,ledger
def decode(root,width,height):
    command=["ffmpeg","-v","error","-threads","2","-i",root/"stage.mkv","-fps_mode","passthrough","-enc_time_base","1:1000",
             "-f","rawvideo","-pix_fmt","rgb24","-"]
    with subprocess.Popen(command,stdout=subprocess.PIPE) as ff:
        while True:
            buf=ff.stdout.read(width*height*3)
            if not buf:break
            assert len(buf)==width*height*3
            yield Image.frombytes("RGB",(width,height),buf)
        assert ff.wait()==0

unit=[complex(math.cos(x*math.tau/32),math.sin(x*math.tau/32)) for x in range(32)]
def signal(px,begin,end,y):
    assert (end-begin)%32==0
    c=sum((px[x,y][2]-px[x,y][0])*unit[x%32] for x in range(begin,end))
    return (math.atan2(c.imag,c.real)*32/math.tau,abs(c)*2/(end-begin))
def modulo(d):
    return (d+16)%32-16

def glass(root,report,ledger):
    data=load(root,"motion")
    dx,dy,dw,dh=data["dock"]
    width,height=data["output"]
    assert [report["width"],report["height"]]==[width,height]
    center=[]
    rim=[]
    shift=[]
    idle=[]
    dock=[]
    # Sample full stripe cycles on a band that always lies inside the test
    # window. No icon or counter position is used to date a video frame.
    for row,img in zip(ledger,decode(root,width,height),strict=True):
        pixels=img.load()
        phase=row["phase"]
        if phase in ("window-still","window-move","window-land"):
            panel=row["stageEstimate"]["panel"]
            x,y,w,h=panel
            assert x<1100 and 1408<=x+w
            # From the identical frame: the unobscured client, the glass face,
            # then two bands near the top rim right of the optical centre.
            base,amplitude=signal(pixels,1248,1408,33)
            core,contrast=signal(pixels,1248,1408,y+h-6)
            edge,edge_contrast=signal(pixels,1248,1408,y+1)
            line,sharp=signal(pixels,1248,1408,y+2)
            result=dict(face=round(modulo(core-base),3),rim=round(modulo(edge-base),3),
                        rim2=round(modulo(line-base),3),referencePhase=round(base,3),
                        faceContrast=round(contrast/amplitude,4),rimContrast=round(edge_contrast/amplitude,4))
            row["stripe"]=result
            if phase=="window-move":
                center.append(abs(result["face"]))
                rim.append(abs(result["rim"]))
                shift.append(result["faceContrast"])
            else:idle.append(result["face"])
        if phase.startswith("dock-"):
            # Colour difference from the undistorted stripe directly above.
            def differs(x,y,tolerance):
                a,b=pixels[x,y],pixels[x,712]
                return max(abs(a[k]-b[k]) for k in (0,1,2))>=tolerance
            top=next((y for y in range(dy-12,height) if sum(differs(x,y,16)
                     for x in range(dx+36,dx+dw-36,8))>=10),height)
            if top==height:
                row["dock"]={"visible":False}
                continue
            changed=0
            candidate=0
            for side in (0,1):
                for sx in range(-3,23):
                    xx=dx+sx if side==0 else dx+dw-1-sx
                    for sy in range(-3,min(23,height-top)):
                        # Ignore the anti-aliased edge and up to two pixels of
                        # frame-to-reference registration error.
                        if math.hypot(23.5-sx,23.5-sy)<26.5:continue
                        candidate+=1
                        if differs(xx,top+sy,24):changed+=1
            info=dict(visible=True,top=top,outside=changed,inspected=candidate)
            if top+3<height:
                start=dx+dw-119
                clear,amplitude=signal(pixels,start,start+96,712)
                rimx,c=signal(pixels,start,start+96,top+2)
                info.update(rim=round(modulo(rimx-clear),3),contrast=round(c/amplitude,3))
            dock.append(info)
            row["dock"]=info
    dockrim=[abs(f["rim"]) for f in dock if "rim" in f]
    report["glass"]=dict(panelFaceErrorPx=stats(center),panelRimShiftPx=stats(rim),
        panelContrastRatio=stats(shift),panelIdleSpanPx=round(max(idle)-min(idle),4) if idle else None,
        dockRimShiftPx=stats(dockrim),dockCornerDifferences=stats([s["outside"] for s in dock]),
        dockCornerTests=sum(f["inspected"] for f in dock),dockRimVariance=round(statistics.pstdev(dockrim),4) if dockrim else None)

if __name__=="__main__":
    for arg in sys.argv[1:]:
        root=Path(arg)
        metrics,rows=movie(root)
        if (root/"motion.json").is_file():glass(root,metrics,rows)
        (root/"video-analysis.json").write_text(json.dumps(metrics,indent=2))
        (root/"frame-log.json").write_text(json.dumps(rows,indent=2))
        print(root.name,metrics["exposures"],metrics["encodedPTSDriftMs"],metrics.get("glass",""))
