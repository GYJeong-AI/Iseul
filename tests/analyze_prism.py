#!/usr/bin/env python3
"""Optical transfer measurements. The inputs are actual Shell captures.
Nondestructive. Run with one or more evidence directories."""
from pathlib import Path
import json, math, statistics, sys
from PIL import Image, ImageChops as ops, ImageStat

def gray(img):
    return img.convert('L',(.2126,.7152,.0722,0))

def stats(img):
    y=gray(img)
    w,h=y.size
    diff=[ops.difference(y.crop((0,0,w-a,h-b)), y.crop((a,b,w,h))) for a,b in ((1,0),(0,1))]
    stat=ImageStat.Stat(y)
    return dict(luma=stat.mean[0],deviation=stat.stddev[0],
        gradient=sum(ImageStat.Stat(d).mean[0] for d in diff)/2,
        chroma=ImageStat.Stat(img.convert('HSV')).mean[1],range=y.getextrema())

def compare(src,dst):
    a,b=gray(src).tobytes(),gray(dst).tobytes()
    n=len(a)
    x,y=sum(a)/n,sum(b)/n
    cov=sum(p*q for p,q in zip(a,b))/n-x*y
    var=lambda p,v:sum(i*i for i in p)/n-v*v
    groups={}
    for name,l,h in [('low',0,101),('middle',101,171),('high',171,256)]:
        bucket=[q for p,q in zip(a,b) if l<=p<h]
        if len(bucket)>20:
            groups[name]=dict(count=len(bucket),mean=statistics.mean(bucket),sd=statistics.pstdev(bucket))
    return dict(correlation=cov/math.sqrt(max(.00000001,var(a,x)*var(b,y))),bins=groups)

def sample(root,name,region):
    image=Image.open(root/(name+'.png')).convert('RGB')
    x,y,w,h=region
    if image.size!=(w,h): image=image.crop((x,y,x+w,y+h))
    assert image.size==(w,h)
    return image

def transitions(img,column):
    # Resolve the horizontal displacement of a stripe by following its edge
    # from the flat centre into the left or right curved corners. Use each
    # row's own mid-level for luminance-independent edge detection.
    y=gray(img)
    w,h=y.size
    data=[]
    for row in (2,3,4,5,6,8,10,12,15,18,25,33,h//2):
        p=y.crop((column,row,column+64,row+1)).tobytes()
        t=(min(p)+max(p))/2
        indices=[column+i+(t-a)/(b-a) for i,(a,b) in enumerate(zip(p,p[1:])) if min(a,b)<=t<max(a,b)]
        data.append(dict(row=row,edges=indices))
    return data

def analyze(root):
    spec=json.loads((root/'prism.json').read_text())
    result=dict(stage=spec['stage'],bounds=spec['bounds'],tests={},widgets={})
    for row in spec['rows']:
        name=row['name']
        region=row['region']
        W,H=region[2:]
        inputs={k:sample(root,name+'-'+k,region) for k in ('raw','pane','blur-only')
                if (root/(name+'-'+k+'.png')).exists()}
        inner={k:f.crop((20,20,W-20,H-20)) for k,f in inputs.items()}
        item=result['tests'][name]=dict(params=row['params'],**{k:stats(v) for k,v in inner.items()},
            transfer=compare(inner['raw'],inner['pane']))
        if name.startswith('stripes'):
            item['transitions']={k:transitions(v,6) for k,v in inputs.items()}
        if name.startswith('scene') and name.endswith('-30'):
            # Storage's asynchronous first response can resize the card
            # between the initial metadata snapshot and a capture. Verify
            # the connected block of changed lines on the actual two images.
            layers=[Image.open(root/(name+'-'+k+'.png')).convert('RGB') for k in ('raw','pane')]
            delta=ops.difference(*layers)
            for ident,box in row.get('bounds',spec['bounds']).items():
                x,top,width,height=box
                scan=delta.crop((x+20,0,x+width-20,delta.height)).getprojection()[1]
                y=bottom=top+height//2
                assert scan[y],(name,ident,box)
                while y and scan[y-1]:y-=1
                while bottom<len(scan) and scan[bottom]:bottom+=1
                confirmed=[x,y,width,bottom-y]
                assert abs(top-y)<90 and abs(top+height-bottom)<90,(name,ident,box,confirmed)
                imgs=[layer.crop((x+20,y+20,x+width-20,bottom-20)) for layer in layers]
                result['widgets'].setdefault(name,{})[ident]=dict(plate=confirmed,raw=stats(imgs[0]),pane=stats(imgs[1]),
                                                                transfer=compare(*imgs))
        if name in ('scene-dark-30','scene-light-30','fine-grid-dark-30'):
            print(root.name,name,*(k+':'+','.join('%.3f'%item[k][f] for f in ('gradient','deviation','chroma'))
                for k in ('raw','blur-only','pane')), 'correlation=%.3f'%item['transfer']['correlation'])
    (root/'optical-transfer.json').write_text(json.dumps(result,indent=1)+'\n')
    return result

if __name__=='__main__':
    for arg in sys.argv[1:]:analyze(Path(arg))

