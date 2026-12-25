#!/usr/bin/env python3
"""Supplement the regular 120 Hz suite with the two terminals and Shell system surfaces.
Painting, actor transforms and the output of a client are distinct observations."""
from pathlib import Path
from collections import Counter
import hashlib, sys
from prism_rate import base, out, evidence, read, pairs, stat
from prism_visual import initial
from compare_release import export, pct, number, mean


def validate(v):
    target=hashlib.sha256((base/('build/variants/prism-'+v)/'checksums.json').read_bytes()).hexdigest()
    assert target!=initial
    rows=[]
    frames=[]
    conditions={}
    actions={}
    for case in ['surface','terminal']:
        for tag,manifest in [('v1',initial),(v,target)]:
            p=evidence/f'prism-{case}-rate-{tag}-120'
            env=read(p,'environment')
            assert read(p,'run')['passed'] and env['build_manifest']==manifest
            assert not env['record'] and not env['x11'] and not env['stock'] and env['native_gl']
            assert env['monitor']=='1440x900@120'
            config={k:env[k] for k in ('gnome','scale','text_scale','wall','monitor','second','scheme','names','detail','blur','display_scale')}
            assert conditions.setdefault(case,config)==config
            d=read(p,'observed')
            assert abs(d['hz']-120)<.5 and len(d['rows'])==52
            labels=Counter(r['name'] for r in d['rows'])
            assert len(labels)==52 and actions.setdefault(case,labels)==labels
            for row in d['rows']:
                name=row['name']
                fs=row['frames']
                changes=[]
                for i,f in enumerate(fs):
                    offset,cost,*bounds=f
                    assert len(bounds) in (0,5) and 0<=cost<=offset<=row['duration']
                    if bounds:assert 0<=bounds[0]<=255 and bounds[3]>=0 and bounds[4]>=0
                    if i and bounds!=fs[i-1][2:]:changes.append(i)
                    frames.append(dict(session=p.name,action=name,paint=i+1,ms=number(offset),paint_ms=number(cost),
                         actor_mapped=bool(bounds),**dict(zip(('opacity','x','y','w','h'),map(number,bounds or [None]*5)))))
                # No movement is a valid observation, including a client-only
                # repaint. Do not fill in the interval after the last change.
                window=fs[max(0,changes[0]-1):changes[-1]+1] if changes else []
                intervals=[b[0]-a[0] for a,b in pairs(window)]
                paints=[f[1] for f in fs]
                rows.append(dict(session=p.name,manifest=manifest[:10],component=case,action=name,
                    duration_ms=number(row['duration']),paints=len(fs),stage_first_ms=number(fs[0][0]) if fs else None,
                    paint_avg_ms=mean(paints),paint_p95_ms=pct(paints,.95),paint_p99_ms=pct(paints,.99),
                    mapped=sum(len(f)>2 for f in fs),changed=len(changes),**stat(intervals)))
            print(p.name,len(labels),'actions',sum(len(r['frames']) for r in d['rows']),'paints')
    export(out/'native-actions.csv',rows)
    export(out/'native-frames.csv',frames)


if __name__=='__main__':validate(sys.argv[1])
