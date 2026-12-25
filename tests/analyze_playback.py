#!/usr/bin/python3
"""Pair per-upload times with the next stage paint. Never infer physical scanout."""
from analyze_perf import LOG,analyze,mean,load,quantiles
import argparse
from bisect import bisect_left
import json

def trial(name):
    d=LOG/name
    result=analyze(d)
    profile=load(d,'perf')
    clips=load(d,'inputs')
    result['clips']=clips
    for row,detail in zip(profile['traces'],load(d,'playback'),strict=True):
        phase=row['name']
        label=phase+'.webm' if phase+'.webm' in clips else phase+'.mp4'
        spec=clips[label]
        points=detail['samples']
        assert len(points)==row['decoded']
        assert all(sample['width']==spec['width'] and sample['height']==spec['height'] for sample in points)
        paints=row['frames']
        presented={}
        pending=0
        for sample in points:
            ts=sample['t']-row['t0']
            frame=bisect_left(paints,ts+sample['uploadMs'])
            if frame==len(paints):pending+=1
            else:presented[frame]=ts
        waits=[paints[i]-t for i,t in presented.items()]
        changes=[paints[i] for i in presented]
        intervals=[b-a for a,b in zip(changes,changes[1:])]
        missing=len(points)-pending-len(presented)
        assert all(v>=0 for v in waits)
        result['scenarios'][phase].update(
            upload=quantiles([p['uploadMs'] for p in points]),
            stageContentP95=quantiles(intervals)['p95'],
            toStageP95=quantiles(waits)['p95'],
            coalesced=missing,noLaterPaintInWindow=pending,
            stageContentHz=round(len(presented)/row['secs'],3),
            opaqueHints=sum(p['opaque'] for p in points),inputRate=spec['fps'],
            regions=sum(bool(p.get("region")) for p in points),
            uploadFraction=round(mean([p.get('changedRows',p['height'])/p['height'] if p.get('region') else 1 for p in points]),5))
    return result

def compare(label,trials,prior):
    results=[trial(name) for name in trials]
    assert all(item[k]==results[0][k] for item in results for k in ('clips','rendererFlag','geometry','version'))
    assert all(item['legacy']==(prior=='v41' and i in (0,3)) for i,item in enumerate(results))
    out={'inputs':results[0]['clips'],'note':'Virtual stage paint opportunities. No physical presentation timing.',
         'sequence':[prior,'Next','Next',prior],'runs':results,'average':{}}
    for tag,indices in [(prior,[0,3]),('Next',[1,2])]:
        one,two=[results[i] for i in indices]
        assert one['manifest']==two['manifest']
        out['average'][tag]={}
        for phase in one['scenarios']:
            selected=[one['scenarios'][phase],two['scenarios'][phase]]
            stats={k:mean(row[k] for row in selected) for k in ('cpu','shellCPU','pss','boardPower','boardGpu',
                   'decodeFPS','stageContentHz','stageContentP95','toStageP95','coalesced','noLaterPaintInWindow')}
            for k in ('upload','paint','shellMiB','shellGpu'):
                for suffix in ('p50','p95','avg'):
                    stats[k+'_'+suffix]=mean(r[k][suffix] for r in selected)
            out['average'][tag][phase]=stats
            print(tag,phase,*(round(stats[k],2) if stats[k]!=None else '–'
                    for k in ('cpu','upload_p50','paint_p95','decodeFPS','stageContentHz','stageContentP95','pss','boardPower')))
    (LOG/(label+'-playback.json')).write_text(json.dumps(out,indent=2))

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('label')
    p.add_argument('runs',nargs=4)
    p.add_argument('--prior',default='v41')
    args=p.parse_args()
    compare(args.label,args.runs,args.prior)
