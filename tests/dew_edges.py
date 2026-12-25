#!/usr/bin/python3
"""Bound the support of native window corner variation, with no masking."""
import argparse
from itertools import combinations
import json
from pathlib import Path
from PIL import Image,ImageChops
from dew_compare import diff
from dew_recheck import evaluate


def inspect(a,b):
    d=diff(a,b)
    if not d['changed']:
        return dict(d,maximumCornerDepth=0,outsideCorner=0,samples=[])
    delta=ImageChops.difference(a,b)
    peak=ImageChops.lighter(*delta.split()[:2])
    peak=ImageChops.lighter(peak,delta.split()[2])
    w,h=a.size
    points=[]
    for left,top in [(0,0),(w-8,0),(0,h-8),(w-8,h-8)]:
        for x in range(left,left+8):
            for y in range(top,top+8):
                if peak.getpixel((x,y)):
                    depth=max(min(x+1,w-x),min(y+1,h-y))
                    points.append((depth,x,y,delta.getpixel((x,y))))
    return dict(d,maximumCornerDepth=max((pt[0] for pt in points),default=0),
                outsideCorner=d['changed']-len(points),samples=points)


def summary(rows):
    return dict(total=len(rows),different=sum(bool(d['changed']) for d in rows),
        maxDelta=max(d['peak'] for d in rows),peakPixels=max(d['changed'] for d in rows),
        maxDepth=max(d['maximumCornerDepth'] for d in rows),
        outsideCorners=max(d['outsideCorner'] for d in rows))


def compare(dest,folders):
    controls={}
    output={}
    assert len({evaluate(folder,'edges') for folder in folders})==1
    for folder in folders:
        controls[folder.name]=ctrl={}
        for tag in ['glass','static','plain']:
            seq=[]
            for i in range(1,6):
                with Image.open(folder/f'repeat-{i}-{tag}.png') as im:
                    assert im.size==(1072,700)
                    seq.append(im.convert('RGB'))
            ctrl[tag]=seq
            output[folder.name+'/'+tag]=[inspect(a,b) for a,b in combinations(seq,2)]
        output[folder.name+'/held']=[inspect(a,b) for a,b in zip(ctrl['glass'],ctrl['static'])]
    a,b=(controls[folder.name] for folder in folders)
    for tag in ['glass','static','plain']:
        output['paired/'+tag]=[inspect(x,y) for x,y in zip(a[tag],b[tag])]
    stats={k:summary(rows) for k,rows in output.items()}
    dest.write_text(json.dumps(dict(summary=stats,probes=output),indent=1)+'\n')
    for k,stat in stats.items():print(k,*stat.values())


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('dest',type=Path)
    p.add_argument('folders',nargs=2,type=Path)
    args=p.parse_args()
    compare(args.dest,args.folders)
