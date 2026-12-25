#!/usr/bin/env python3
"""Compare native message label pixel cores against the same plate with the
text hidden. Emphasize high-coverage glyph cores, not AA fringe pixels."""
from PIL import Image,ImageChops
from pathlib import Path
import json,sys
from analyze_contrast import lum,q
from analyze_cast import load

def read(d,n): return Image.open(d/(n+'.png')).convert('RGB')
def measure(d):
    rows=[]
    for info in load(d,'banners'):
        tag=info['name']
        if not (d/(tag+'-plate.png')).exists():continue
        a=read(d,tag);b=read(d,tag+'-plate')
        x,y,w,h=info['box']
        aa=a.load();bb=b.load()
        diff=ImageChops.difference(a,b)
        assert diff.crop((x+18,y+10,x+w-60,y+h-15)).getbbox()
        # Fixed fixture font/theme/size. Never combine header with title to
        # mask low contrast secondary labels. Omit app icon and close button.
        for label,x1,y1,x2,y2 in [('source',40,20,120,42),('age',124,20,195,42),
                       ('title',14,50,212,76),('body',14,78,329,106)]:
            observed=[]
            for j in range(y+y1,y+y2):
                for i in range(x+x1,x+x2):
                    p,r=aa[i,j],bb[i,j]
                    if max(abs(m-n) for m,n in zip(p,r))<=6: continue
                    l,m=lum(p),lum(r)
                    observed.append((max(l,m)+.05)/(min(l,m)+.05))
            if not observed:raise AssertionError([tag,label])
            rows.append(dict(case=tag,part=label,ink_pixels=len(observed),p90=round(q(observed,.9),3),
                p95=round(q(observed,.95),3),max=round(max(observed),3)))
    print(d.name,'minimum core p95 by label:',{k:min((r['p95'],r['case']) for r in rows if r['part']==k) for k in sorted({r['part'] for r in rows})})
    (d/'banner-contrast.json').write_text(json.dumps(rows,indent=1)+'\n')
    return rows
if __name__=='__main__':
    for arg in sys.argv[1:]:measure(Path(arg))
