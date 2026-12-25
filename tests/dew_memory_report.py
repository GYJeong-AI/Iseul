#!/usr/bin/python3
"""Report per-run memory changes. Never substitute a post-GC number for idle."""
import argparse
from pathlib import Path
from statistics import median
from dew_report import read, write

LABELS=('ready','motion','mid','end','idle','reclaimed')
STEPS=(('motion','ready'),('mid','motion'),('end','mid'),('end','motion'),
       ('idle','end'),('reclaimed','idle'),('reclaimed','motion'))
ORDER=('stock','aurora','iseul')


def inspect(folder):
    assert read(folder/'run.json')['passed']
    env=read(folder/'environment.json')
    run=read(folder/'dew.json')
    assert run['plan']==env['dew_plan']=='memory'
    assert run['variant']==env['dew_group'] and run['run']==env['dew_run']
    assert env['rounds']>=60 and not env['record']
    assert run['hz']==120 and run['starts'][0]['bounds']==[183,91,1072,700]
    conditions=tuple(env[k] for k in ('snap_revision','browser_version','monitor','scale','native_gl',
                                      'scheme','test_version','browser_nvidia','blur','rounds','detail'))
    deferred=env.get('defer_reports')
    conditions+= (bool(env.get('trace_collections')),deferred or None)
    if env['detail']:
        assert [s['tag'] for s in run['starts']]==['warm','test']
        cycles=read(folder/'cycles.json')
        assert len(cycles)==env['rounds'] and all(c['blurred'] and c['windowCount']==1 for c in cycles)
    else:
        assert [s['tag'] for s in run['starts']]==['test']
    record=dict(variant=run['variant'],run=run['run'],folder=folder.name)
    gauges={}
    last=None
    points=[]
    for label,expected in zip(LABELS, [0,0,env['rounds']//2]+[env['rounds']]*3):
        raw=read(folder/f'memory-{label}.json')
        request=raw['request']
        stamp=request['clock']
        assert raw['label']==label and request['cycles']==expected and request['children']==2
        assert last is None or stamp>last
        if label=='idle':
            assert stamp-last>=65_000_000
        last=stamp
        samples=dict(raw['stats'])
        if deferred and (label in ('ready','motion','mid') or deferred=='idle' and label=='end'):
            assert not samples and raw['skipped']=='deferred'
        else:
            assert samples['parent.processes']==1 and samples['all.processes']>1
        for prefix in ('before','after','settled'):
            for name,value in raw.get(prefix,{}).items():
                samples[prefix+'.'+name]=value
        gauges[label]=samples
        for key,value in sorted(samples.items()):
            points.append(dict(record,checkpoint=label,cycle=expected,metric=key,value=value))
    differences=[]
    for final,prior in STEPS:
        for key in sorted(gauges[final].keys() & gauges[prior].keys()):
            a,b=gauges[prior][key],gauges[final][key]
            differences.append(dict(record,change=final+'-'+prior,metric=key,
                                    initial=a,final=b,delta=b-a))
    return conditions,record,points,differences


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('dest',type=Path)
    parser.add_argument('runs',type=Path,nargs='+')
    args=parser.parse_args()
    groups=[inspect(f) for f in args.runs]
    assert len({data[0] for data in groups})==1
    order=[[record['run'] for _,record,*_ in groups if record['variant']==arm] for arm in ORDER]
    assert len({tuple(sorted(x)) for x in order})==1 and len(set(order[0]))==len(order[0])>0
    summary=[]
    changes=[r for data in groups for r in data[3]]
    for variant in ORDER:
        arm=[r for r in changes if r['variant']==variant]
        for final,initial in STEPS:
            code=final+'-'+initial
            phase=[r for r in arm if r['change']==code]
            columns={}
            for row in phase:
                columns.setdefault(row['metric'],[]).append(row)
            for key,measurements in sorted(columns.items()):
                values=[r['delta'] for r in measurements]
                summary.append(dict(variant=variant,change=code,metric=key,n=len(values),
                    medianInitial=median(r['initial'] for r in measurements),
                    medianFinal=median(r['final'] for r in measurements),medianDelta=median(values),
                    minimum=min(values),maximum=max(values)))
    args.dest.mkdir(exist_ok=True,parents=True)
    write(args.dest/'runs.csv',[r[1] for r in groups])
    write(args.dest/'reports.csv',[p for r in groups for p in r[2]])
    write(args.dest/'changes.csv',changes)
    write(args.dest/'aggregate.csv',summary)
    for variant in ORDER:
        print(variant)
        for end,start in STEPS:
            rows=[r for r in summary if r['variant']==variant and r['change']==end+'-'+start]
            values={r['metric']:round(r['medianDelta'],2) for r in rows}
            print(end+'-'+start,[values.get(k,'NOT_RUN') for k in (
                'before.parent.Pss','before.parent.Pss_Anon','all.resident-unique','all.heap-allocated',
                'all.unknownHeap','all.explicit.js-non-window','all.explicit.window-objects','all.ghost-windows')])

if __name__=='__main__':
    main()
