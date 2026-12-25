#!/usr/bin/python3
import json,sys,statistics
from pathlib import Path
from PIL import Image,ImageStat,ImageChops

def analyze(path):
    trace=json.loads((path/'segment-trace.json').read_text())
    result={}
    for name in ['tap','swipe','reverse']:
        t=json.loads((path/(name+'-trace.json')).read_text())
        start=t['start']
        frames=[dict(f,time=round(f['ms']-start,2)) for f in trace['frames'] if 0<=f['ms']-start<=t['rows'][-1]['after']]
        first=t['input'][0]['time']
        last=t['input'][-1]['time']
        threshold=next((e['time'] for e in frames if e['active'] and e['time']>=first),None)
        last_active=max((e['time'] for e in frames if e['active']),default=None)
        settled=next((e['time'] for e in frames if e['time']>=last and not e['active'] and e['time']>(last_active or 0)),None)
        edge=[e['time'] for e in frames if e['ring']>.01]
        peaks=[];ink=[]
        for i,row in enumerate(t['rows']):
            pic=Image.open(path/(row['file']+'.png')).convert('RGB')
            roi=pic.crop((26,23,pic.width-26,pic.height-23))
            # Number of dark text pixels for each third of the control.
            band=[]
            for idx in range(3):
                cell=roi.crop((round(idx*roi.width/3)+3,5,round((idx+1)*roi.width/3)-3,roi.height-5))
                band.append(sum(cell.convert('L').histogram()[:121]))
            ink.append(band)
            if i:
                diff=ImageChops.difference(roi,previous)
                peaks.append(round(sum(ImageStat.Stat(diff).mean)/3,3))
            previous=roi
        result[name]=dict(screens=len(ink),gtkPaints=len(frames),firstEvent=first,finalRelease=last,
            initialResponse=None if threshold is None else round(threshold-first,2),
            releaseToRest=None if settled is None else round(settled-last,2),
            lastRing=None if not edge else round(edge[-1]-last,2),peakOpening=max((e['open'] for e in frames),default=0),
            selected=frames[-1]['value'] if frames else None,inkMin=list(map(min,zip(*ink))),inkMax=list(map(max,zip(*ink))),
            maxMeanAbsChange=max(peaks),consecutiveDeltas=peaks,textInk=ink,allFrames=frames)
        print(path,name,{k:v for k,v in result[name].items() if k not in ('consecutiveDeltas','textInk','allFrames')})
    (path/'motion.json').write_text(json.dumps(result,indent=2))
if __name__=='__main__':
    for p in sys.argv[1:]: analyze(Path(p))
