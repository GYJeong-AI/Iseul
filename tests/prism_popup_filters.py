#!/usr/bin/env python3
"""Compare an alternative menu filter with the released and disabled versions."""
import sys,math,statistics
from PIL import Image,ImageChops,ImageStat

from prism_audit import evidence,base,read,sha
from compare_release import report,export,number,pct
from prism_rate import out


def main(v,suffix='abccba'):
    root=evidence/f'prism-popup-cost-{v}-wide-{suffix}'
    cfg=read(root/'environment.json')
    assert cfg['monitor']=='2560x1080@120' and cfg['native_gl'] and cfg['counters'] and cfg['dense']
    assert cfg['build_manifest']==sha(base/f'build/variants/prism-{v}/checksums.json')
    assert read(root/'refresh.json')['modes'][0]['hz']==120 and read(root/'run.json')['passed']
    trials=read(root/'popup-filters.json')
    assert [r['key'] for r in trials['runs']]==['shell','gaussian','none','none','gaussian','shell']
    assert len(set(tuple(r['box']) for r in trials['runs']))==1
    x,y,w,h=[round(z) for z in trials['runs'][0]['box']]
    bounds=x+20,y+22,x+w-20,y+h-22
    source=None
    report(out/'menu-filters',[root])
    perf=read(root/'perf.json')
    data=read(root/'observations.json')
    results=[]
    for i,row in enumerate(trials['runs']):
        assert row['active']>=7 and row['radius']==15
        name=row['key']+'-'+str(i)
        with Image.open(root/(name+'.png')) as img:
            crop=img.convert('RGB').crop(bounds)
        if source is None:source=crop
        diff=ImageStat.Stat(ImageChops.difference(source,crop))
        rmse=number(math.sqrt(statistics.mean(diff.sum2)/diff.count[0]))
        for stage in ('menu','submenu'):
            label=stage+'-'+name
            run,=[r for r in perf['traces'] if r['name']==label]
            assert len(run['requests'])==12
            a=data['scenarios'][label]
            shown=run['frames']
            # Each 400ms cycle starts with a request to open/close. Exclude
            # intentional pauses from interval statistics, not the first
            # input-to-paint lag or any intervening missed paints.
            intervals=[]
            starts=[]
            for t in run['requests']:
                frames=[f for f in shown if t<=f<t+180]
                assert frames
                intervals.extend(y-x for x,y in zip(frames,frames[1:]))
                starts.append(frames[0]-t)
            sample=dict(stage=stage,mode=row['key'],order=i,held_interior_rmse=rmse,elapsed_s=number(run['secs']),
                 cpu=a['cpu'],paints=len(shown),p95_paint_ms=pct(run['paint'],.95),first_p95_ms=pct(starts,.95),
                 gap_p95_ms=pct(intervals,.95),late=sum(d>12.5 for d in intervals),intervals=len(intervals),
                 graphics_mhz=a['graphicsClock']['avg'],device_gpu=a['boardGpu'],device_w=a['boardPower'])
            results.append(sample)
            print(*sample.values())
    export(out/'menu-filters/compare.csv',results)

if __name__=='__main__':main(*sys.argv[1:])
