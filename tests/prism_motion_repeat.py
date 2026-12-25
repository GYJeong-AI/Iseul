#!/usr/bin/python3
"""Time the actor sweep separate from screen readback and repeated input."""
from collections import defaultdict,Counter
from compare_release import export,number,mean,pct
from prism_audit import base,out,evidence,read,initial,sha
import sys

def summary(group,frames,steps):
    gaps=[f['dt'] for f in frames if f['dt'] is not None]
    spent=[f['paint'] for f in frames]
    long=[f for f in frames if f['dt'] and f['dt']>12.5]
    return dict(**group,gestures=len(steps),paints=len(frames),intervals=len(gaps),
        all_three=sum(f['tracked'] for f in frames),
        max_xy_error_px=number(max(f['deviation'] for f in frames)),
        cpu_shell_pct=number(100*sum(s['shellCpuMs'] for s in steps)/sum(s['duration'] for s in steps)),
        paint_avg_ms=mean(spent),paint_p95_ms=pct(spent,.95),paint_p99_ms=pct(spent,.99),
        dt_mid_ms=pct(gaps,.5),dt_p95_ms=pct(gaps,.95),dt_p99_ms=pct(gaps,.99),
        dt_max_ms=number(max(gaps)),long_gaps=len(long),
        long_pct=number(100*len(long)/len(gaps)),with_paint_over_budget=sum(f['paint']>1000/120 for f in long),
        probe_p95_ms=pct([f['probe'] for f in frames],.95))

def run(v,tag='series'):
    new=sha(base/f'build/variants/prism-{v}/checksums.json')
    prior=None
    settings={}
    ledger=[]
    rounds=[]
    groups=defaultdict(list)
    rollup=defaultdict(list)
    for n,(release,take) in enumerate([('v1',1),(v,1),(v,2),('v1',2)],1):
        m=initial if release=='v1' else new
        p=evidence/f'prism-blur-{release}-motion-{tag}-{take}'
        cfg=read(p/'environment.json')
        assert cfg['build_manifest']==m and not cfg['record'] and cfg['names']
        assert cfg['monitor']=='1440x900@120' and cfg['blur'] and cfg['native_gl'] and cfg['detail']
        assert read(p/'run.json')['passed'],p.name
        for k in ['rounds','wall','gnome','detail','minimal_services','scale','scheme','display_scale','no_dock','stock']:
            assert cfg[k]==settings.setdefault(k,cfg[k])
        tr=read(p/'subpixel.json')
        assert abs(tr['rate']-120)<.5 and tr['reference']==(m==initial)
        assert len(tr['guards'])==8 and all(g['rejected'] and g['blur'] and
            (m==initial or g['restored']) for g in tr['guards'])
        counts=Counter()
        for s in tr['sweeps']:
            mode=s['mode']
            counts[mode]+=1
            assert prior is None or s['at']>prior
            prior=s['at']+s['duration']*1000
            model=dict(release=m[:10],mode=mode)
            label=dict(**model,order=n,run=p.name,take=take,gesture=counts[mode])
            prev=None
            rows=[]
            for i,item in enumerate(s['list']):
                assert item['live'] and item['client'] and all(item['mapped'])
                ok=all(item['flags'])
                assert (ok and item['delta']<.01) or m==initial
                assert item['paintMs'] is not None and item['paintMs']>=0
                diff=item['ms']-prev if prev is not None else None
                prev=item['ms']
                rows.append(dict(**label,index=i,ms=item['ms'],dt=number(diff),paint=item['paintMs'],
                    probe=item['probeMs'],tracked=int(ok),deviation=item['delta']))
            ledger.extend(rows)
            groups[m,mode]+=rows
            rollup[m,mode].append(s)
            rounds.append(summary(label,rows,[s]))
        assert counts==dict(dynamic=cfg['rounds'],static=cfg['rounds'])
    totals=[]
    for (m,mode),frames in groups.items():
        totals.append(summary(dict(release=m[:10],mode=mode),frames,rollup[m,mode]))
    for name,records in [('motion-repeat',totals),('motion-repeat-gestures',rounds),('motion-repeat-frames',ledger)]:
        export(out/(name+'.csv'),records)
    for row in totals:
        print(row['release'],row['mode'],row['paints'],row['all_three'],row['cpu_shell_pct'],
              row['paint_p95_ms'],row['dt_p95_ms'],row['dt_p99_ms'],row['long_gaps'],row['long_pct'])

if __name__=='__main__':run(*sys.argv[1:])
