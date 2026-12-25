#!/usr/bin/python3
"""Measure native notification occlusion and contrast in unmodified captures."""
import argparse,json,statistics
from pathlib import Path
from PIL import Image,ImageChops

def lum(px):
    def linear(n):
        return n/(255*12.92) if n<=10 else ((n/255+.055)/1.055)**2.4
    return sum(a*linear(b) for a,b in zip((.2126,.7152,.0722),px))

def contrast(a,b):
    return (max(a,b)+.05)/(min(a,b)+.05)

def quantify(directory):
    stats=[]
    for stack in sorted(directory.glob("*-stack.png")):
        name=stack.stem[:-6]
        a=Image.open(stack).convert("RGB")
        b=Image.open(directory/(name+"-covered.png")).convert('RGB')
        diff=ImageChops.difference(a,b)
        count=sum(sum(c.histogram()[4:]) for c in diff.split())
        stats.append({"theme":name,"different_channels_gt3":count,"pixels":a.width*a.height,
                      "max_delta":max(t[1] for t in diff.getextrema())})
    dialogs=[]
    for d in json.loads((directory/'dialogs.json').read_text()):
        name="-".join(d[k] for k in ("theme","mode","name"))
        image=Image.open(directory/(name+".png")).convert('RGB')
        x,y,w,h=d['bounds']
        # Native title band. Representative glyph-to-panel contrast from
        # percentiles, not a full accessibility certification.
        region=image.crop((x+int(w*.18),y+15,x+int(w*.82),y+max(36,int(h*.36))))
        luminances=sorted(map(lum,region.get_flattened_data() if hasattr(region,'get_flattened_data') else region.getdata()))
        median=statistics.median(luminances)
        glyph=luminances[round(len(luminances)*(.01 if d['mode']=='light' else .989))]
        dialogs.append({"id":name,"title_contrast_est":round(contrast(glyph,median),2),"bounds":d['bounds'],
                        "layer":d.get('backdrop')})
    return {"stack":stats,"dialogs":dialogs}

def main():
    p=argparse.ArgumentParser()
    p.add_argument("directories",type=Path,nargs="+")
    for path in p.parse_args().directories:
        stats=quantify(path)
        (path/"pixels.json").write_text(json.dumps(stats,indent=2))
        print(path.name,"stack delta",[x['different_channels_gt3'] for x in stats['stack']],
              "title ratio",[x["title_contrast_est"] for x in stats["dialogs"]])

if __name__=="__main__":main()
