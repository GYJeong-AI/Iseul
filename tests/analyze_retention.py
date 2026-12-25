#!/usr/bin/python3
"""Client process, GDK paint, glibc allocator scopes. Values reflect a private app only."""
from pathlib import Path
import argparse
import json
import math
import statistics

root = Path(__file__).resolve().parents[1]/'evidence'

def ms(points, name):
    observed=sorted(x[name] for x in points if name in x)
    return dict(count=len(observed), p50=round(statistics.median(observed),3),
                p95=round(observed[math.ceil(.95*len(observed))-1],3),
                peak=round(observed[-1],3))

def analyze(name):
    d=root/name
    readings=json.loads((d/'retention.json').read_text())
    results=json.loads((d/'retention-timing.json').read_text())
    env=json.loads((d/'environment.json').read_text())
    assert json.loads((d/'run.json').read_text())['passed']
    visits=results['timings']
    assert len(visits)%28==0 and len(readings)==len(visits)//28+4
    assert not any(x for k,x in readings[-1]['weak'].items())
    def summarize(x):
        return dict(index=x['index'],pss=round(x['Pss']/1024,2),heap=round(x['mapping']['heap']/1024,2),
            allocated=round(x['allocator']['used']/1024,2),free=round(x['allocator']['free']/1024,2),
            fds=x['fds'],widgets=x['widgets'],decoders=x.get('decoders'))
    first,finish,idle,trim=readings[1],readings[-4],readings[-2],readings[-1]
    cpu=finish['cpu']-first['cpu']
    elapsed=finish['elapsed']-first['elapsed']
    series=visits[28:]
    stats=dict(run=name,renderer=results['renderer'],arenas=results['arenas'],pages=len(visits),
               cpuPerVisitMs=round(1000*cpu/len(series),2),percentCPU=round(100*cpu/elapsed,2),
               msPerVisit=round(1000*elapsed/len(series),3),handler=ms(series,'handler'),
               paint=ms(series,'untilPaint'),coalesced=sum(x.get("coalesced",0) for x in series),
               first=summarize(first),last=summarize(finish),idle=summarize(idle),trim=summarize(trim),
               preset=env['variant'],manifest=env.get('build_manifest'),geometry=env['monitor'],
               evolution=[summarize(x) for x in readings[:-3]])
    print(name,stats['renderer'],stats['arenas'],stats['last']['pss'],stats['idle']['pss'],stats['trim']['pss'],
          stats['last']['free'],stats['cpuPerVisitMs'],stats['percentCPU'],stats['handler']['p95'],
          stats['paint']['p95'],stats['coalesced'])
    return stats

if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('name')
    p.add_argument('runs',nargs='+')
    a=p.parse_args()
    values=[analyze(r) for r in a.runs]
    assert len(set((r['geometry'],r['pages']) for r in values))==1
    (root/(a.name+'-retention.json')).write_text(json.dumps(values,indent=2))
