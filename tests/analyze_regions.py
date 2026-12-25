#!/usr/bin/python3
"""Flat and split uploads, AB and BA on identical inputs."""
from pathlib import Path
from PIL import Image,ImageChops
from statistics import median,mean
import json,sys

def analyze(paths):
    grouped={}
    for path in paths:
        seq=json.loads((path/'regions.json').read_text())
        assert len(seq)==30
        for s in seq:
            w=s['width']
            n=s['rows']
            tag=s['mode']
            assert len(s['elapsed'])==len(s['paint'])==16
            key=(w,n)
            if tag=='partial':
                with Image.open(path/f'{w}-{n}-partial.png') as a,Image.open(path/f'{w}-{n}-full.png') as b:
                    delta=ImageChops.difference(a.convert('RGB'),b.convert('RGB'))
                    assert not delta.getbbox(),(path,w,n,delta.getbbox())
                    # Both the band and its unchanged surroundings must be visible.
                    assert a.getpixel((120,10))[:3]!=a.getpixel((120,290))[:3]
            agg=grouped.setdefault(key,dict(width=w,rows=n,fraction=s['ratio']))
            for metric,stat in [('upload',median(s['elapsed'])),('cpu',s['cpuMs']/16),('paint',median(s['paint']))]:
                k=tag+'_'+metric
                agg.setdefault(k,[]).append(round(stat,3))
    result=[]
    for key in sorted(grouped):
        values=grouped[key]
        stats={k:(round(mean(v),3) if isinstance(v,list) else v) for k,v in values.items()}
        result.append(stats)
        print(*[stats[k] for k in ('width','rows','full_upload','partial_upload','full_cpu','partial_cpu')])
    return {'trials':[p.name for p in paths],'averages':result,'perTrial':list(grouped.values())}

if __name__=='__main__':
    data=analyze([Path(p) for p in sys.argv[2:]])
    Path(sys.argv[1]).write_text(json.dumps(data,indent=2))
