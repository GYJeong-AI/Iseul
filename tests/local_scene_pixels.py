"""Check actual pixel response to window changes in the isolated scene tests."""
import json
from pathlib import Path
import sys

from PIL import Image, ImageStat


def average(image, box=None):
    return [round(c,2) for c in ImageStat.Stat(image.crop(box) if box else image).mean[:3]]


def check(path):
    assert json.loads((path/'run.json').read_text())['passed']
    def rgb(name):
        with Image.open(path/(name+'.png')) as image:
            return image.convert('RGB')
    if (path/'layers.json').exists():
        result={}
        for mode in ['static','live','restore']:
            image=rgb(mode+'-split')
            left=average(image,(415,49,500,62))
            right=average(image,(700,49,785,62))
            result[mode]=dict(left=left,right=right)
            if mode=='live':
                assert right[0]-left[0]>20 and left[2]-right[2]>20
                # A read at the centre between two windows should interpolate.
                centre=average(image,(578,49,582,62))
                assert left[0]+4<centre[0]<right[0]-4,centre
                result[mode]['centre']=centre
            else:
                assert max(abs(a-b) for a,b in zip(left,right))<=1
        assert result['static']==result['restore']
    else:
        result={}
        rows=json.loads((path/'scene.json').read_text())
        for row in rows:
            name=row['name']
            blue=rgb(name+'-blue')
            gold=rgb(name+'-gold')
            a,b=average(blue),average(gold)
            assert b[0]-a[0]>18 and a[2]-b[2]>18,(name,a,b)
            item=dict(blue=a,gold=b)
            if (path/(name+'-split.png')).exists():
                mix=rgb(name+'-split')
                w,h=mix.size
                # Compare each half with the same side of the two controls,
                # leaving a 20% gap either side for the blur transition.
                for tag,box,expected,other in [('left',(0,0,int(w*.3),h),blue,gold),
                                             ('right',(int(w*.7),0,w,h),gold,blue)]:
                    mean=average(mix,box)
                    def distance(ref):
                        return sum(abs(a-b) for a,b in zip(mean,average(ref,box)))
                    assert distance(expected)<distance(other)*.55,(name,tag,mean)
                    item[tag]=mean
            result[name]=item
        assert {'shutdown','logout','restart','dock','dock-label','dock-menu','tasks',
                'metrics','dateMenu','quickSettings','banner','volume','tooltip'}<=result.keys()
    print(path.name,len(result),'PASS',file=sys.stderr)
    return result


if __name__=='__main__':
    print(json.dumps({p.name:check(p) for p in map(Path,sys.argv[1:])},indent=2))
