#!/usr/bin/python3
"""Screen-registered, same-actor A/B/A comparisons. No resizing or filters."""
from pathlib import Path
import json,sys
from PIL import Image
from analyze_cards import compare
def analyze(root):
    info=json.loads((root/'fidelity.json').read_bytes())
    output={}
    scale=info['scale']
    monitor,=info['monitors']
    assert abs(scale-monitor['pixelScale'])<.025
    for row in info['frames']:
        name=row['name']
        targets=[root/(name+'-'+suffix+'.png') for suffix in ('production','direct','restored')]
        if not all(path.exists() for path in targets):continue
        first,middle,last=(Image.open(path).convert('RGB') for path in targets)
        assert first.size==middle.size==last.size
        assert (first.width,first.height)==(round(monitor['width']*scale),round(monitor['height']*scale))
        samples={}
        assert len(row["dimensions"])==7
        for id,(x,y,w,h) in row["dimensions"].items():
            left,top,right,bottom=tuple(round(x*scale) for x in (x,y,x+w,y+h))
            assert 0<=left<right<=first.width and 0<=top<bottom<=first.height
            assert w>32 and h>32
            box=(left,top,right,bottom)
            a,b,c=(f.crop(box) for f in (first,middle,last))
            samples[id]=dict(direct=compare(a,b),repeated=compare(a,c),restored=compare(b,c))
        output[name]=samples
    def summary(key):
        values=[stats[key] for row in output.values() for stats in row.values()]
        return dict(total=len(values),exact=sum(not v['changed'] for v in values),
            peak=max([v['peak'] for v in values],default=None),
            **{tag:sum(v[tag] for v in values) for tag in ('pixels','changed','above1','above3','above16')})
    record=dict(display=monitor,scale=scale,production=summary("direct"),control=summary("repeated"),restored=summary("restored"),samples=output)
    (root/'precision-report.json').write_text(json.dumps(record,indent=2))
    print(root.name,record["production"],record["control"])
    if record["production"]["changed"]:
        for name,items in output.items():
            bad=[(tag,r["direct"]["changed"],r["direct"]["peak"],r["repeated"]["changed"])
                 for tag,r in items.items() if r["direct"]["changed"]]
            if bad:print(name,bad)
if __name__=="__main__":
    for arg in sys.argv[1:]:analyze(Path(arg))
