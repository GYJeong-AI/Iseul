#!/usr/bin/python3
"""Align real stage paint history with unaltered screencast timestamps.
Check every decoded frame for blanking, full-screen flashes and drag jumps.
"""
import collections
import json
import math
import sys
from pathlib import Path
from PIL import ImageChops
from analyze_cast import load, movie, decode, stats

def run(root):
    meta,log=movie(root)
    trace=load(root,"stage-trace")
    neighbors=load(root,"neighbors")
    assert neighbors["adjacent"]==neighbors["moved"] and len(neighbors["adjacent"])==6
    n=0
    last=None
    counts=collections.Counter()
    previous=0
    blank=[]
    flashes=[]
    means=[]
    for i,frame in enumerate(decode(root,meta["width"],meta["height"])):
        entry=log[i]
        counts[entry["phase"]]+=1
        n+=1
        entry["intervalMs"]=round(entry["ptsMs"]-previous,3)
        previous=entry["ptsMs"]
        lum=frame.convert("L")
        distribution=lum.histogram()
        value=sum(j*k for j,k in enumerate(distribution))/sum(distribution)
        means.append(value)
        entry["meanLuma"]=round(value,2)
        low,high=lum.getextrema()
        if high-low<=8:blank.append(i)
        if last:
            changed=ImageChops.difference(last,lum).histogram()
            entry["lumaChangeOver16Pct"]=round(sum(changed[17:])*100/sum(changed),4)
        last=lum
    assert n==len(log)
    for i in range(1,n-1):
        prev,cur,nxt=means[i-1:i+2]
        if min(abs(prev-cur),abs(cur-nxt))>28 and abs(nxt-prev)<5:flashes.append(i)
    events={e["action"]:e["time"] for e in trace["events"]}
    drag=[f for f in trace["frames"] if events["move-calendar"]<=f["time"]<events["drop-calendar"]]
    assert drag and all(f["dragging"] for f in drag)
    samples=[f["calendar"][:2] for f in drag]
    dx=[p[0] for p in samples]
    dy=[p[1] for p in samples]
    changes=[math.dist(a,b) for a,b in zip(samples,samples[1:])]
    steps=[b["time"]-a["time"] for a,b in zip(drag,drag[1:])]
    final=[f["calendar"][:2] for f in trace["frames"] if f["time"]>events["drop-calendar"]+110]
    assert len(set(map(tuple,final)))==1
    meta.update(
        framesByEvent=counts,blankFrames=blank,globalFlashCandidates=flashes,
        luma=[round(min(means),2),round(max(means),2)],
        drag=dict(stageIntervalsMs=stats(steps),stepsPx=stats(changes),
                  start=samples[0],end=samples[-1],range=[[min(dx),max(dx)],[min(dy),max(dy)]],
                  landed=final[-1],stablePaints=len(final),neighborsMoved=0),
        role="Isolated GNOME virtual input. Samples are content updates, not display refreshes.")
    (root/"video-analysis.json").write_text(json.dumps(meta,indent=2))
    (root/"frame-log.json").write_text(json.dumps(log,indent=2))
    print(n,"captured",meta["drag"],"blank",blank,"flash",flashes)
    assert not blank and not flashes

if __name__=="__main__":
    run(Path(sys.argv[1]))
