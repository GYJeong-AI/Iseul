#!/usr/bin/env python3
"""Read actual Shell AA ink by subtracting the same crop with only text hidden."""
from pathlib import Path
from PIL import Image, ImageChops
import json,sys,math

def analyze(d):
    rows=json.loads((d/'clock.json').read_text())
    for row in rows:
        name=row['id']
        curr,raw=[Image.open(d/(name+key+'.png')).convert('RGB') for key in ('','-raw')]
        delta=ImageChops.difference(curr,raw).convert('L')
        x,y,w,h=row['box']
        sx,sy=curr.width/w,curr.height/h
        l,t,width,height=row['capsule']
        threshold=max(18,delta.getextrema()[1]*.28)
        mask=delta.point(lambda p:255 if p>=threshold else 0)
        left,top,right,bottom=mask.getbbox()
        up=top/sy+y-t
        down=height+t-y-bottom/sy
        ty=row['label'][1]
        iy=row['ink'][1]+row['ink'][3]/2
        off=(row.get('native') or [0,0])[1]
        pango=ty+iy/max(1,round(row['logical'][3]/row['label'][3]))+off-(t+height/2)
        row.update(coverage=[left,top,right,bottom],aaThreshold=threshold,
            scaleXY=[sx,sy],top=round(up,3),bottom=round(down,3),errorY=round((up-down)/2,3),
            pangoError=round(pango,3),clipped=min(up,down)<0)
        print(name,'%.2f %.2f err%+.2f Pango%+.2f'%(up,down,(up-down)/2,pango),row['positions'],row.get('native'),row['ink'][1::2])
    (d/'clock-report.json').write_text(json.dumps(rows,ensure_ascii=False,indent=2)+'\n')
    return rows
if __name__=='__main__':
    for path in sys.argv[1:]:
        print(path)
        analyze(Path(path))
