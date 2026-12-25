#!/usr/bin/python3
"""Measure specified text colours against actual behind-glyph pixels, not antialiasing."""
import json,math,statistics,sys
from pathlib import Path
from PIL import Image
from functools import lru_cache

LINEAR=[n/3294.6 if n<=10 else ((n/255+.055)/1.055)**2.4 for n in range(256)]
@lru_cache(maxsize=100000)
def lum(rgb):
    r,g,b=rgb
    return LINEAR[r]*.2126+LINEAR[g]*.7152+LINEAR[b]*.0722

def q(values,fraction):
    return sorted(values)[int((len(values)-1)*fraction)] if values else None

def inspect(row,directory):
    name=row['key']
    front=Image.open(directory/(name+'.png')).convert("RGB")
    base=Image.open(directory/(name+'-base.png')).convert("RGB")
    scale=front.width/row['geometry'][2]
    assert base.size==front.size
    a,b=front.load(),base.load()
    summaries=[]
    everything=[]
    for i,entry in enumerate(row['labels']):
        x,y,w,h=[round(n*scale) for n in entry['box']]
        r,g,blue,opacity=entry['color']
        color=r,g,blue
        alpha=opacity/255*entry['opacity']/255
        values=[]
        for j in range(max(0,y),min(y+h,base.height)):
            for k in range(max(0,x),min(x+w,base.width)):
                orig=b[k,j]
                paint=a[k,j]
                if orig==paint: continue
                # Select interiors and strong partial coverage. Ignore a
                # changed pixel if its colour moved away from the text.
                dr=r-orig[0];dg=g-orig[1];db=blue-orig[2]
                energy=dr*dr+dg*dg+db*db
                if not energy:continue
                delta=(paint[0]-orig[0])*dr+(paint[1]-orig[1])*dg+(paint[2]-orig[2])*db
                ratio=delta/energy
                if not .40*alpha <= ratio <= 1.1*alpha:continue
                rgb=color if alpha>=.999 else tuple(round(u+(v-u)*alpha) for u,v in zip(orig,color))
                v=lum(rgb)+.05
                p=lum(orig)+.05
                values.append(max(p,v)/min(p,v))
        everything.extend(values)
        summaries.append(dict(index=i,id=entry['id'],style=entry['style'],color=entry['color'],
            opacity=entry['opacity'],bounds=entry['box'],pixels=len(values),p05=q(values,.05),median=q(values,.50),worst=q(values,0)))
    valid=[s for s in summaries if s['pixels']>=8]
    return dict(name=name,samples=len(everything),labels=len(valid),missing=len(row['labels'])-len(valid),
        min=q(everything,0),p05=q(everything,.05),median=q(everything,.50),
        below=sum(v<4.5 for v in everything),lowLabels=sum(m['p05']<4.5 for m in valid),data=summaries)

def analyze(directory):
    rows=json.loads((directory/'contrast.json').read_bytes())
    results=[inspect(row,directory) for row in rows]
    for r in results:
        print(r['name'],r['labels'],r['lowLabels'],r['missing'],*[round(r[k] or 0,2) for k in ('min','p05','median')],
            str(r['below'])+'/'+str(r['samples']))
    (directory/'legibility.json').write_text(json.dumps(results,indent=1)+'\n')

if __name__=='__main__':
    for arg in sys.argv[1:]:analyze(Path(arg))
