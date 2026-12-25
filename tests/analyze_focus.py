#!/usr/bin/python3
"""Compare same-frame native and optimized widget backgrounds at output resolution."""
import json
import math
from pathlib import Path
import sys
from PIL import Image,ImageChops

def counts(image):
    h=image.histogram()
    return [sum(h[i::256]) for i in range(256)]

def summarize(h):
    n=sum(h)
    def q(percentage):
        acc=0
        for err,count in enumerate(h):
            acc+=count
            if acc>=n*percentage:return err
    mse=sum(e*e*n for e,n in enumerate(h))/n
    return dict(pixels=n//3,max=q(1),p99=q(.99),above2=sum(h[3:]),above8=sum(h[9:]),
                different=n-h[0],mae=round(sum(e*v for e,v in enumerate(h))/n,5),
                psnr=round(10*math.log10(255**2/mse),3) if mse else None)

def run(root):
    results=[]
    for data in json.loads((root/"pairs.json").read_bytes()):
        name=data['name']
        a,b=[Image.open(root/(name+'-'+suffix+'.png')).convert("RGB") for suffix in ('native','fast')]
        diff=ImageChops.difference(a,b)
        assert a.size==b.size
        sx=a.width/data['stage'][2]
        sy=a.height/data['stage'][3]
        total=[0]*256
        rows={}
        for k,(x,y,w,h) in zip(data['inks'],data['bounds']):
            src=diff.crop((max(0,round(x*sx)),max(0,round(y*sy)),
                           min(b.width,round((x+w)*sx)),min(b.height,round((y+h)*sy))))
            hist=counts(src)
            rows[k]=summarize(hist)
            total=[a+b for a,b in zip(total,hist)]
        values=summarize(total)
        results.append(dict(**data,**values,tiles=rows))
        print(name,data['input'],data['radius'],*(values[k] for k in ('mae','psnr','p99','max','above2','above8')))
    (root/'focus.json').write_text(json.dumps(results,indent=2))
if __name__=='__main__':
    for folder in sys.argv[1:]:run(Path(folder))
