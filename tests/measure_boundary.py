"""Compare a real black-background matte against the requested physical SDF."""
from PIL import Image
import math,sys,json
from pathlib import Path

def compare(folder):
    rows=json.loads((folder/'boundary.json').read_text())
    results=[]
    for row in rows:
        surface=row["data"]["calendar"]
        source=Image.open(folder/f'r{row["r"]}.png').convert("L")
        x,y,w,h=surface['rect']
        scale=source.width/rows[0].get('stageWidth',source.width)
        x,y,w,h=[round(v*scale) for v in (x,y,w,h)]
        r=min(surface['uniforms']['corner']*scale,min(w,h)/2)
        center=source.getpixel((x+w//2,y+h//2))
        assert center>130,"Unclear matte"
        p=source.load()
        outside=inside=full=0
        contour=-999.
        for i in range(-4,w+4):
            for j in range(-4,h+4):
                if min(i,w-1-i,j,h-1-j)>r+3*scale:continue
                dx=abs(i+.5-w/2)-w/2+r
                dy=abs(j+.5-h/2)-h/2+r
                sd=math.hypot(max(0,dx),max(0,dy))+min(max(dx,dy),0)-r
                value=p[x+i,y+j]
                if value>center*.5:contour=max(sd,contour)
                if sd>scale and value>max(8,center*.1):outside+=1
                if sd< -scale and value<center*.7:inside+=1
                full+=1
        results.append(dict(radius=r,examined=full,halfContour=round(contour,3),
            brightOutside=outside,missingInside=inside,center=center,region=[x,y,w,h],offscreen=surface['target']))
    (folder/'mask.json').write_text(json.dumps(results,indent=2))
    print(folder.name,[(r['radius'],r['halfContour'],r['brightOutside'],r['missingInside']) for r in results])

if __name__=='__main__':
    for arg in sys.argv[1:]: compare(Path(arg))
