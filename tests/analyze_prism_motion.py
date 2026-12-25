#!/usr/bin/env python3
"""Measure every recorded output frame, preserving original VFR timestamps.
Capture is asynchronous. A nearest stage sample is descriptive, not scan-out.
For the moving-window case the external reference is on the SAME video frame."""
from pathlib import Path
import json, math, statistics, sys
from PIL import ImageChops, ImageStat
from analyze_cast import movie, decode, load, signal, modulo, stats

def analyze(path):
    report,ledger=movie(path)
    mode=load(path,'environment')['case']
    if mode=='osd_scene':
        x,y,w,h=load(path,'osd-scenes')[0]['box']
        roi=(x,y,x+w,y+h)
    elif mode=='banner_scene':
        x,y,w,h=load(path,'banners')[0]['box']
        roi=(x,y,x+w,y+h)
    elif mode=='controls':
        x,y,w,h=load(path,'controls')['dark-rest']['box']
        roi=(x,y,x+w,y+h)
    elif mode in ('studio_controls','page_motion'):
        x,y,w,h=load(path,'bounds')['material-dark']['frame']
        roi=(x+32,y+44,x+w-32,y+h-46)
    elif mode in ('tabs_film','tabs_film_light'):
        x,y,w,h=load(path,'tab-geometry')['region']
        roi=(x,y,x+w,y+h)
    elif mode=='task_menu':
        x,y,w,h=load(path,'task-views')['tasks']['box']
        roi=(x-8,y-8,x+w+122,y+h+148)
    elif mode=='dock_jump':
        # Observe the strip containing the dock throughout the repeated
        # transition from automatic hiding to a fixed layout.
        roi=(0,report['height']-132,report['width'],report['height'])
    elif mode in ('terminal_buttons','tour','motion'):
        # Keep the global extent while the activity moves between windows.
        if mode=='motion':
            from analyze_cast import glass
            glass(path,report,ledger)
        roi=(0,0,report['width'],report['height'])
    else: raise ValueError(mode)
    changes={}
    previous=None
    prevphase=None
    err=[]
    counts={}
    flashes={}
    for i,im in enumerate(decode(path,report['width'],report['height'])):
        row=ledger[i]
        phase=row['phase']
        counts[phase]=counts.get(phase,0)+1
        img=im.crop(roi)
        l=img.convert('L')
        row['mean']=round(ImageStat.Stat(l).mean[0],3)
        row['black']=round(sum(l.histogram()[:6])/(l.width*l.height),5)
        if previous is not None:
            diff=ImageChops.difference(l,previous)
            row['change']=round(ImageStat.Stat(diff).mean[0],3)
            changes.setdefault(phase,[]).append(row['change'])
            row['interval']=round(row['ptsMs']-ledger[i-1]['ptsMs'],2)
            if prevphase==phase and i>1:
                pulse=abs(row['mean']-ledger[i-1]['mean'])-abs(row['mean']-ledger[i-2]['mean'])
                if pulse>5:flashes.setdefault(phase,[]).append([i,round(pulse,3)])
        if (mode,phase) in [('osd_scene','move-start'),('banner_scene','move')]:
            # Four whole stripe periods inside the plate, above the bar and
            # below the refracted rim, same x outside and inside. The hue
            # projection suppresses intensity/tint variation.
            px=im.load()
            start=x+64
            under=mode=='banner_scene'
            a,src=signal(px,start,start+128,y+h+18 if under else y-15)
            b,through=signal(px,start,start+128,y+h-14 if under else y+15)
            d=modulo(b-a)
            row.update(phaseError=round(d,3),source=round(src,2),through=round(through,2))
            if src>20:err.append(abs(d))
        if mode=='controls' and phase=='start':
            box=row['stageEstimate'].get('slider')
            if box:
                sx,sy,sw,sh=box
                line=[im.getpixel((a,sy+sh//2)) for a in range(sx,sx+sw)]
                hits=[a for a,(r,g,b) in enumerate(line) if b-r>70 and g-r>30]
                if hits:row['trackEnd']=max(hits)
        previous=l
        prevphase=phase
    assert i+1==len(ledger)
    report.update(framesByPhase=counts,change={k:stats(v) for k,v in changes.items()},
                  jumps=flashes,blackMax=max(r['black'] for r in ledger))
    if err:
        report['absStripeErrorPixels']=stats(err)
        report['throughAmplitude']=stats([r['through'] for r in ledger if 'through' in r])
    ends=[r['trackEnd'] for r in ledger if 'trackEnd' in r]
    if ends:
        peak=ends.index(max(ends))
        report['track']={'n':len(ends),'start':ends[0],'max':max(ends),'end':ends[-1],
            'unexpectedStepsOver3px':sum((b<a-3 if i<peak else b>a+3) for i,(a,b) in enumerate(zip(ends,ends[1:])))}
    (path/'frame-ledger.json').write_text(json.dumps(ledger,indent=1)+'\n')
    (path/'frames.json').write_text(json.dumps(report,indent=1)+'\n')
    print(path.name,report['exposures'],report.get('absStripeErrorPixels',report.get('track','')),report['jumps'])

if __name__=='__main__':
    for root in sys.argv[1:]:analyze(Path(root))

