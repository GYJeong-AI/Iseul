#!/usr/bin/python3
"""Cost and fidelity of optional Clutter offscreen redirection. Compare against
a fresh redraw with the same wallpaper and the normal no-change noise floor."""
from PIL import Image, ImageChops
from pathlib import Path
from statistics import fmean
import json,sys
def compare(source, image):
    assert source.size==image.size
    r,g,b=ImageChops.difference(source,image).split()
    maximum=ImageChops.lighter(r,ImageChops.lighter(g,b))
    hist=maximum.histogram()
    return dict(pixels=sum(hist),changed=sum(hist[1:]),above1=sum(hist[2:]),above3=sum(hist[4:]),
        above16=sum(hist[17:]),peak=maximum.getextrema()[1],
        mean=sum(i*h for i,h in enumerate(hist))/sum(hist))

def analyze(root):
    data=json.loads((root/'card-cost.json').read_bytes())
    sensors=[json.loads(row) for row in (root/'sensors.jsonl').read_text().splitlines()]
    report={}
    ref=Image.open(root/'static-off.png').convert('RGB')
    # Older recordings included the stage's perspective transform. Validate
    # the actual framebuffer against the monitor and the last visible card.
    env=json.loads((root/'environment.json').read_text())
    width,height=map(int,env["monitor"].split("@")[0].split("x"))
    factor=env["display_scale"] or 1
    logical=(round(width/factor),round(height/factor))
    assert ref.size in ((width,height),logical), (ref.size,logical)
    assert not env["second"]
    scale=ref.width/logical[0]
    assert abs(ref.height/logical[1]-scale)<.002
    report["screen"]=dict(capture=ref.size,logical=logical,scale=scale,
        recordedStage=data['output'],origin="monitor + screenshot")
    for tag in ('off','reset','card','content'):
        target=Image.open(root/f'static-{tag}.png').convert('RGB')
        optical={}
        for name in ('calendar','todo','folders','weather'):
            x,y,w,h=data['geometry'][name]
            crop=tuple(round(i*scale) for i in (x,y,x+w,y+h))
            assert 0<=crop[0]<crop[2]<=ref.width and 0<=crop[1]<crop[3]<=ref.height
            optical[name]=compare(ref.crop(crop),target.crop(crop))
        summary={}
        if tag!='reset':
            trials=[t for t in data['data'] if t['name']==tag]
            paint=sorted([v for t in trials for v in t['paint']])
            intervals=sorted([b-a for t in trials for a,b in zip(t['frames'],t['frames'][1:])])
            vram=[v["vramBytes"]/2**20 for t in trials for x in sensors
                  if t['t0']<=x['ms']<t['t0']+t['elapsed'] for v in x.get('attributed',{}).values()
                  if v['role']=='shell' and 'vramBytes' in v]
            summary=dict(cpu=fmean(t['cpu'] for t in trials),repeats=len(trials),meanPaint=fmean(paint),
                p95Paint=paint[int(.95*len(paint))],frames=len(paint),p95Frame=intervals[int(len(intervals)*.95)],
                vram=fmean(vram) if vram else None,pss=fmean(t['after']['pss'] for t in trials)/1024)
        merged={k:sum(m[k] for m in optical.values()) for k in ('pixels','changed','above1','above3','above16')}
        print(tag,*(f'{k} {v:.2f}' for k,v in summary.items() if k in ('cpu','meanPaint','p95Frame','vram') and v),
              list(merged.values()),max(r['peak'] for r in optical.values()))
        report[tag]=dict(cost=summary,difference=optical,total=merged)
    (root/'cache-analysis.json').write_text(json.dumps(report,indent=2))
if __name__=="__main__":
    for directory in sys.argv[1:]:
        print(Path(directory).name)
        analyze(Path(directory))
