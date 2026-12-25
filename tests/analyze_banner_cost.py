#!/usr/bin/env python3
"""Compare Gaussian implementations under identical motion. The bypass is only a control."""
from pathlib import Path
import json,math,sys,statistics
from PIL import Image,ImageChops,ImageStat
from analyze_cast import load

def analyze(root):
    meta=load(root,'banner-cost')
    x,y,w,h=meta['plate']
    box=(x+22,y+18,x+w-22,y+h-18)
    def image(key):return Image.open(root/(key+'.png')).convert('RGB').crop(box)
    def p95(values):return sorted(values)[math.ceil(len(values)*.95)-1]
    src=image('original-0')
    rows=[]
    for run in load(root,'perf')['traces']:
        key=run['name']
        im=image(key)
        diff=ImageStat.Stat(ImageChops.difference(src,im))
        rmse=math.sqrt(statistics.mean(diff.sum2)/diff.count[0])
        gradient=ImageStat.Stat(ImageChops.difference(im.crop((0,0,im.width-1,im.height)),
            im.crop((1,0,im.width,im.height)))).mean
        gaps=[y-x for x,y in zip(run['frames'],run['frames'][1:])]
        row=dict(test=key,cpu=run['cpu'],shell=run['main'],paints=len(run['frames']),
            avg=statistics.mean(run['paint']),p95=p95(run['paint']),gaps=sum(g>25 for g in gaps),
            rmse=rmse,gradient=statistics.mean(gradient),interval95=p95(gaps))
        row={k:round(v,4) if isinstance(v,float) else v for k,v in row.items()}
        rows.append(row)
        print(' '.join(str(s) for s in row.values()))
    stats=dict(plate=meta['plate'],scene=meta['scene'],radius=meta['radius'],type=meta['type'],runs=rows)
    (root/'filter-cost.json').write_text(json.dumps(stats,indent=1)+'\n')

if __name__=='__main__':
    for p in sys.argv[1:]:analyze(Path(p))
