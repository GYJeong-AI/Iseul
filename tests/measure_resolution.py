"""Unscaled stage crops. Compare actual image detail and decoder target sizes."""
from pathlib import Path
from PIL import Image,ImageStat,ImageChops
import json,sys

def measure(path):
    steps=json.loads((path/"outputs.json").read_text())["steps"]
    stage=next(r for r in steps if r["name"]=="detail")
    image=Image.open(path/"display-detail.png").convert("L")
    w,h=image.size
    region=(w//3,h*5//9,w*2//3,h*7//9)
    patch=image.crop(region)
    p=patch.load()
    # A 4px horizontal period scaled by 3360/3840. An undersampled texture
    # aliases or blurs this signal. No resampling in the measurement.
    x1,y1,x2,y2=region
    assert all(y+bh<y1/(h/stage["monitors"][0]["height"]) for x,y,bw,bh in stage["widgets"].values())
    derivatives=ImageChops.difference(patch.crop((0,0,x2-x1-1,y2-y1)),patch.crop((1,0,x2-x1,y2-y1)))
    return {"run":path.name,"area":region,"stage":image.size,"texture":stage["texture"][:2],
            "meanAbsoluteHorizontalDifference":round(ImageStat.Stat(derivatives).mean[0],3),
            "rmsContrast":round(ImageStat.Stat(patch).stddev[0],3),
            "rgbaBytes":4*stage["texture"][0]*stage["texture"][1],
            "sampleBytes":4*steps[0]["texture"][0]*steps[0]["texture"][1],
            "byLayout":{r["name"]:r["texture"] for r in steps}}

if __name__=="__main__":
    a,b=map(measure,map(Path,sys.argv[1:3]))
    assert a["area"]==b["area"] and a["stage"]==b["stage"]
    print(json.dumps([a,b],indent=2))
