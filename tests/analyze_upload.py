#!/usr/bin/python3
"""Check frame visibility, equality, CPU cost and upload timing independently."""
from pathlib import Path
import json,sys,statistics
from PIL import Image,ImageChops

def run(base):
    rows=json.loads((base/'uploads.json').read_bytes())
    output=[]
    def quantiles(x):
        return [round(statistics.median(x),3),round(sorted(x)[int(.95*(len(x)-1))],3)]
    def rgb(width,mode,side):
        with Image.open(base/f'{width}-{mode}-{side}.png') as image:return image.convert('RGB')
    for r in rows:
        if 'error' in r:
            print(r['width'],r['mode'],r['error'])
            output.append(r)
            continue
        width,mode=r['width'],r['mode']
        pictures=[rgb(width,mode,side) for side in ('zero','one')]
        ref=[rgb(width,'straight',side) for side in ('zero','one')]
        assert ImageChops.difference(*pictures).getbbox() is not None
        identical=all(ImageChops.difference(a,b).getbbox() is None for a,b in zip(pictures,ref))
        item=dict(width=width,mode=mode,exact=identical,upload=quantiles(r['elapsed']),toPaint=quantiles(r['paints']),
                  cpuMs=round(r['cpuMs']/len(r['elapsed']),3),sampleCount=len(r['elapsed']),pssMiB=round(r['pss']/1024,1))
        print(*item.values())
        output.append(item)
    (base/'upload-summary.json').write_text(json.dumps(output,indent=2))
if __name__=='__main__':
    for path in sys.argv[1:]:run(Path(path))
