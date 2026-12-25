#!/usr/bin/env python3
"""GTK brightness A-B-C-C-B-A. Keep non-shipping drawing shortcuts apart."""
from collections import defaultdict
from statistics import median
import sys

from compare_release import export, number
from prism_audit import base, evidence, read, sha
from prism_rate import out, stat
from prism_tabrepeat import classify


def main(v):
    manifest=sha(base/f'build/variants/prism-{v}/checksums.json')
    settings={}
    rows=[]
    samples=defaultdict(list)
    runs=[]
    previous=0
    for order,(name,n) in enumerate([('vulkan',1),('gl',1),('area',1),('area',2),('gl',2),('vulkan',2)],1):
        root=evidence/f'prism-tabs-rate-{v}-120-driver-{name}-{n}'
        ctl,visits,intervals,_=classify(root,manifest,'inherit',order,False)
        observed=read(root/'segment-trace.json')
        cfg=read(root/'environment.json')
        renderer='gl' if name=='gl' else 'vulkan'
        assert cfg['gsk']==renderer and cfg['case']=='tabs_rate'
        assert observed['renderer'].lower()==renderer+'renderer'
        assert cfg['dense']==('experiment' in observed)==(name=='area')
        for k in ('monitor','wall','scale','scheme','display_scale','text_scale','no_dock',
                  'gnome','blur','x11','native_gl','record','minimal_services','detail','names','rounds'):
            assert cfg[k]==settings.setdefault(k,cfg[k]),k
        exp=observed.get('experiment',{})
        if exp:
            assert exp['regions']>60 and exp['skipped']==0 and len(exp['capture'])>=10
        a=observed['frames']
        assert a[0]['ms']>previous
        previous=a[-1]['ms']
        assert len(visits)==15 and intervals
        row=dict(session=root.name,mode=name,order=order,renderer=renderer,
                 control_only=bool(exp),manifest=manifest[:10],visits=len(visits),
                 regions=exp.get('regions'),median_raster_ms=number(median(exp['capture'])) if exp else None,
                 first_active_ms=number(median(r['first_active_ms'] for r in visits)),
                 rest_after_release_ms=number(median(r['rest_after_release_ms'] for r in visits)),
                 **stat([r['dt_ms'] for r in intervals]))
        runs.append(row)
        for phase in ('all','palette','fade','control'):
            samples[name,phase].extend(r['dt_ms'] for r in intervals if phase=='all' or r['phase']==phase)
    for (mode,phase),gaps in samples.items():
        assert gaps
        rows.append(dict(mode=mode,phase=phase,manifest=manifest[:10],control_only=mode=='area',
                         over25=sum(x>25 for x in gaps),over50=sum(x>50 for x in gaps),**stat(gaps)))
        print(mode,phase,*(rows[-1][k] for k in ('intervals','p50_ms','p95_ms','p99_ms','over_pct','over50')))
    export(out/'tab-driver-runs.csv',runs)
    export(out/'tab-driver-summary.csv',rows)


if __name__=='__main__':main(sys.argv[1])
