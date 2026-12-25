#!/usr/bin/python3
"""Decode every original private screencast frame, match it to the monotonic
input and paint log and inspect the upper-right corner of the tracked window.
No interpolation, rate conversion, alignment by image content or screenshots.
"""
import argparse
import bisect
import csv
import hashlib
import json
from pathlib import Path
import statistics as st
import subprocess

from PIL import Image, ImageChops, ImageStat

def decode(path,n,size):
    w,h=size
    command=['ffmpeg','-v','error','-nostdin','-threads','2','-i',str(path),
             '-an','-fps_mode','passthrough','-pix_fmt','rgb24','-f','rawvideo','pipe:1']
    with subprocess.Popen(command,stdout=subprocess.PIPE) as proc:
        try:
            for _ in range(n):
                raw=proc.stdout.read(w*h*3)
                if len(raw)!=w*h*3:raise ValueError('Fewer frames than samples')
                yield Image.frombytes('RGB',size,raw)
            if proc.stdout.read(1):raise ValueError('More frames than samples')
        finally:
            proc.stdout.close()
            if proc.wait():raise ValueError('Decoding failed')

def delta(first,last):
    if first is None:return None
    channels=ImageChops.difference(first,last).split()
    hist=ImageChops.lighter(channels[0],ImageChops.lighter(*channels[1:])).histogram()
    return sum(hist[9:])

def localization(previous,current):
    if previous is None:return None,None,None,None
    channels=ImageChops.difference(previous,current).split()
    maximum=ImageChops.lighter(channels[0],ImageChops.lighter(*channels[1:]))
    mask=maximum.point([0]*9+[255]*247)
    return (mask.histogram()[255],mask.getbbox(),mask.crop((176,0,314,34)).histogram()[255],
            mask.crop((0,90,314,192)).histogram()[255])


def analyze(folder):
    def read(file):return json.loads((folder/(file+'.json')).read_bytes())
    profile=read('environment')
    assert read('run')['passed'] and profile['record'] and profile['monitor']=='1440x900@120'
    cast=read('cast')
    samples=cast['samples']
    trace=read('stage-trace')
    frames=trace['frames']
    events=trace['events']
    stage=[f['time'] for f in frames]
    marks=[e['time'] for e in events]
    assert len(stage)>0 and len(events)>2 and all(f['blur'] and not f['root'] for f in frames)
    assert stage==sorted(stage) and marks==sorted(marks)
    # PTS is relative to the stream clock. Offset includes residual transport
    # latency. Record the range, do not report it as input-to-photon latency.
    offsets=[clock-pts for pts,clock in samples]
    offset=st.median(offsets)
    start=events[1]['time']
    old=older=None
    records=[]
    prev_time=None
    for n,(image,(pts,clock)) in enumerate(zip(decode(folder/'stage.mkv',len(samples),(1440,900)),samples)):
        at=offset+pts
        j=max(0,min(len(frames)-1,bisect.bisect_right(stage,at)-1))
        k=max(0,bisect.bisect_right(marks,at)-1)
        entry=frames[j]
        action=events[k]['action']
        x,y,w,h=entry['window']
        ax,ay,aw,ah=entry['transformed']
        # Bounds of client exclude the Wayland shadow. Account for the test
        # translating the window behind the panel. During Shell transforms,
        # only record changes; do not classify them as stationary defects.
        if action in ('under-panel','metrics-hold','leave-panel'):y=ay+23
        x1=min(1440,max(314,round(x+w)-2))
        y0=min(900-192,max(34,round(y)))
        roi=image.crop((x1-314,y0,x1,y0+192))
        checksum=hashlib.sha256(roi.tobytes()).hexdigest()
        ms=round(at-start,3)
        total,location,buttons,body=localization(old,roi)
        row=dict(index=n,ptsMs=round(pts-samples[0][0],4),elapsedMs=ms,action=action,
                 sinceEventMs=round(at-marks[k],3),clockResidualMs=round(clock-at,3),
                 gapMs=round(at-prev_time,3) if prev_time else None,paintIndex=j,
                 ageOfPaintMs=round(at-stage[j],3),x=x1-314,y=y0,w=w,h=h,
                 changedAbove8=total,changedBox=location,controlsArea=buttons,bodyArea=body,
                 meanLuma=round(ImageStat.Stat(roi.convert('L')).mean[0],3),
                 sha256=checksum,metrics=' '.join(entry['metrics']),oneFrameReturn=False)
        # Flag a high-amplitude excursion followed by a return at the same
        # location. Intentional animation under a moving window is disclosed.
        if older is not None and row['changedAbove8']>600 and (records[-1]['changedAbove8'] or 0)>600:
            match=all((a['x'],a['y'],a['action'])==(row['x'],row['y'],action) for a in records[-2:])
            if match and delta(older,roi)<100:records[-1]['oneFrameReturn']=True
        records.append(row)
        prev_time=at
        older,old=old,roi
    assert len(samples)==len(records)
    with (folder/'frame-analysis.csv').open('w',newline='') as stream:
        writer=csv.DictWriter(stream,fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)
    segments={}
    for label in [e['action'] for e in events]:
        section=[r for r in records if r['action']==label]
        if not section:continue
        internal=section[1:]
        segments[label]=dict(frames=len(section),start=section[0]['elapsedMs'],last=section[-1]['elapsedMs'],
            maxGapMs=max((r['gapMs'] for r in internal),default=None),
            distinctCrops=len(set(r['sha256'] for r in section)),
            changesAbove8=sum(r['changedAbove8']>0 for r in internal),
            peakChangedPixels=max((r['changedAbove8'] for r in internal),default=0),
            controlsPeak=max((r['controlsArea'] for r in internal),default=0),
            bodyPeak=max((r['bodyArea'] for r in internal),default=0),
            excursions=[r['index'] for r in section if r['oneFrameReturn']],
            metricChanges=len(set(r['metrics'] for r in section))-1)
    report=dict(samples=len(samples),paints=len(frames),firstInputMs=round(start-(offset+samples[0][0]),2),
        offsetRangeMs=round(max(offsets)-min(offsets),3),missingBlur=sum(not x['blur'] for x in frames),
        rootReads=sum(x['root'] for x in frames),spikes=[r['index'] for r in records if r['oneFrameReturn']],
        segments=segments)
    (folder/'frame-analysis.json').write_text(json.dumps(report,indent=1)+'\n')
    print(folder.name,report['samples'],report['paints'],'spikes',report['spikes'])
    for name in ['maximized-hold','osd','banner','metrics-hold','settled']:
        print(name,segments.get(name))

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('folders',nargs='+',type=Path)
    for d in parser.parse_args().folders:analyze(d)
