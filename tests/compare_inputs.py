#!/usr/bin/env python3
"""Summarise virtual input to stage paint. Keep unpainted motions in the denominator."""
from collections import defaultdict
from pathlib import Path
import json
import sys
from compare_release import export, pct, number, mean
from analyze_perf import load

def main(out, runs):
    out.mkdir(parents=True, exist_ok=True)
    inputs=[]
    samples=[]
    by_kind=defaultdict(list)
    conf={}
    for root in runs:
        env=load(root,'environment')
        assert env['case']=='latency' and not env['record'] and load(root,'run')['passed']
        data=load(root,'latency')
        release='1.0.0-'+env['build_manifest'][:10]
        for key in ('monitor','second','scheme','scale','display_scale','text_scale','gnome','native_gl','wall','x11'):
            assert conf.setdefault(key,env[key]) == env[key],key
        for key in ('screen','start','hz'):
            assert conf.setdefault(key,data[key]) == data[key],key
        for name, count in [('sparse',64), ('continuous',320), ('menu',8), ('hold',1)]:
            assert len(data[name])==count
            for i,v in enumerate(data[name]):
                def delta(a,b):
                    if a not in v or b not in v:
                        return None
                    d=number(v[b]-v[a])
                    if d<0:
                        raise ValueError(f'nonmonotone {root}/{name}/{i}')
                    return d
                obs=dict(run=root.name,release=release,stage=name,index=i,
                        dispatch_ms=delta('requested','captured'),after_capture_ms=delta('captured','painted'),
                        latency_ms=delta('requested','painted'),period_ms=number(v.get('period')))
                inputs.append(obs)
                by_kind[(name,release)].append(obs)
    for (name,release),items in by_kind.items():
        row=dict(stage=name,release=release,runs=len(set(v['run'] for v in items)),injected=len(items))
        for key in ('dispatch_ms','after_capture_ms','latency_ms','period_ms'):
            vals=[s[key] for s in items if s[key] is not None]
            row[key+'_n']=len(vals)
            row[key+'_avg']=mean(vals)
            for p in (50,95,99):
                row[key+f'_p{p}']=pct(vals,p/100)
        samples.append(row)
    export(out/'input-events.csv',inputs)
    export(out/'latency.csv',samples)
    (out/'input.json').write_text(json.dumps(dict(conditions=conf,summary=samples),indent=1)+'\n')
    for row in samples:
        print(*(row[k] for k in ('stage','release','injected','latency_ms_n','latency_ms_p50','latency_ms_p95')))

if __name__=='__main__':
    main(Path(sys.argv[1]),[Path(a) for a in sys.argv[2:]])
