#!/usr/bin/python3
"""Independent optical registration from the panel of alternating vertical stripes.
Do not assume the dash has identical size when being untracked and tracked again."""
from analyze_cast import movie, decode, stats
import collections, json, math, sys
from pathlib import Path
from PIL import ImageChops

def analyze(root):
    dimensions,ledger=movie(root)
    w,h=dimensions['width'],dimensions['height']
    assert (w,h)==(1440,900)
    x0=482
    y0=790
    entries=[]
    for frame,image in zip(ledger,decode(root,w,h),strict=True):
        region=image.crop((x0,y0,w-x0,h))
        ref=image.crop((x0,712,w-x0,713)).resize(region.size)
        diff=ImageChops.difference(region,ref)
        r,g,b=diff.split()
        md=ImageChops.lighter(r,ImageChops.lighter(g,b)).point(lambda x:255 if x>=24 else 0)
        bounds=md.getbbox()
        if not bounds:continue
        x,y,sw,sh=bounds
        width,height=sw-x,sh-y
        if width<190 or height<28:continue  # need at least one full 24px corner + fringe
        # Measure the actual rim, not the native allocation a frame either side.
        pixels=md.load()
        bleed=[0,0]
        tests=0
        for side in (0,1):
            for sx in range(23):
                xx=x+sx if not side else sw-1-sx
                for sy in range(min(23,height)):
                    if math.hypot(23.5-sx,23.5-sy)<26.5:continue
                    tests+=1
                    if pixels[xx,y+sy]:bleed[side]+=1
        state=frame['stageEstimate']
        entries.append(dict(i=frame['index'],t=frame['ptsMs'],phase=frame['phase'],bounds=[x+x0,y+y0,width,height],
            native=state.get('bg',state.get('dock',[]))[:4],bleed=bleed,tests=tests))
    summary=dict(exposures=len(ledger),suitable=len(entries),outside=sum(sum(e["bleed"]) for e in entries),
        pixels=sum(e["tests"] for e in entries),defects=[e["i"] for e in entries if sum(e["bleed"])],
        widths=dict(collections.Counter(e['bounds'][2] for e in entries)))
    (root/"jump-analysis.json").write_text(json.dumps(dict(summary=summary,frames=entries),indent=2))
    print(root.name,summary)
    for e in [e for e in entries if sum(e["bleed"])][:3]:print(e)
if __name__=="__main__":
    for name in sys.argv[1:]:analyze(Path(name))
