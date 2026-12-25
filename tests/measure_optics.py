#!/usr/bin/python3
"""Compare raw GTK/Clutter stage samples. No compositing or resampling."""
import argparse,hashlib,json,math
from pathlib import Path
from PIL import Image,ImageChops,ImageStat

def focus(root):
    entries=json.loads((root/'optics.json').read_text())
    data={r['name']:r['entries'] for r in entries}
    out={}
    for start,end in [('wall-zero','wall-lens'),('focus-0','focus-24'),('focus-24','focus-60'),
                      ('bend-0','bend-65'),('bend-65','bend-100')]:
        left,right=[Image.open(root/(tag+'.png')).convert('RGB') for tag in (start,end)]
        diff=ImageChops.difference(left,right)
        results=out[start+' to '+end]={}
        for key,params in data[start].items():
            x,y,w,h=params['rect']
            assert params['rect']==data[end][key]['rect'],(key,params['rect'],data[end][key]['rect'])
            region=diff.crop((x,y,x+w,y+h))
            r=min(params['params']['corner'],w/2,h/2)
            ring=max(2,min(w*.2,h*.2,8))
            counts=dict(corners=0,edge=0,interior=0)
            totals=dict.fromkeys(counts,0)
            for j in range(h):
                for i in range(w):
                    a=abs(i+.5-w/2)-w/2+r
                    b=abs(j+.5-h/2)-h/2+r
                    d=math.hypot(max(a,0),max(b,0))+min(max(a,b),0)-r
                    if d>2: part='corners'
                    elif d>=-ring-2: part='edge'
                    else: part='interior'
                    totals[part]+=1
                    counts[part]+=int(max(region.getpixel((i,j)))>4)
            results[key]=dict(changedOver4=counts,pixels=totals,meanAbsChange=round(sum(ImageStat.Stat(region).mean)/3,3))
            if key in ('topbar','dock'):
                assert counts['edge']>0,(key,start,end,counts)
                if 'bend' in start:
                    assert not counts['interior'] and not counts['corners'], (key,counts)
    return out

def blur(root):
    result={}
    for mode in ('dynamic','static'):
        samples=sorted(root.glob(mode+'-*.png'))
        result[mode]={'captures':len(samples),'distinct':len(set(hashlib.sha256(Image.open(f).convert('RGB').tobytes()).digest() for f in samples))}
    result['clones']=[{k:row.get(k) for k in ('tag','src','sampledBlur','originalBlur','sourceOpacity')}
                      for row in json.loads((root/'blur.json').read_text())]
    return result

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('paths',nargs='+',type=Path)
    args=p.parse_args()
    for root in args.paths:
        analysis=focus(root) if (root/'optics.json').is_file() else blur(root)
        (root/'pixels.json').write_text(json.dumps(analysis,ensure_ascii=False,indent=2)+'\n')
        print(root,'pixel analysis',len(analysis))
