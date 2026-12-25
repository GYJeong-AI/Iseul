#!/usr/bin/env python3
"""Group the two archived releases by display mode, keeping per-run CPU ranges.
Run after compare_release.py and compare_inputs.py for both display modes.
A gap compares compositor paint timestamps, never physical presentation."""
from pathlib import Path
from collections import defaultdict, Counter
import csv, json, hashlib, sys
from compare_release import export, number
from prism_visual import initial, base, evidence

bench=base/'docs/prism/bench'

def read(d,name):
    with (d/(name+'.csv')).open(encoding='utf-8-sig') as f:
        return list(csv.DictReader(f))

def metadata(src):
    return json.loads(src.read_bytes())

def release(v):
    m=base/('build/variants/prism-'+v)/'checksums.json'
    return hashlib.sha256(m.read_bytes()).hexdigest()

def inspect(hz,v):
    folder=bench/('120hz' if hz==120 else '')
    refs=[initial,release(v)]
    names=['1.0.0-'+i[:10] for i in refs]
    assert names[0]!=names[1]
    conditions={}
    seen=set()
    per_run=read(folder,'runs')
    inputs=read(folder,'input-events')
    for row in per_run+inputs:
        name=row['run']
        assert row['release'] in names
        if name in seen:continue
        seen.add(name)
        root=evidence/name
        cfg=metadata(root/'environment.json')
        assert metadata(root/'run.json')['passed'] and cfg['native_gl'] and not cfg['record']
        assert not cfg['legacy'] and not cfg['stock'] and not cfg['x11'] and not cfg['blur']
        assert cfg['build_manifest']==refs[names.index(row['release'])],name
        settings=[cfg[k] for k in ['wall','monitor','scale','scheme','text_scale','second',
                  'display_scale','detail','names','dense','gnome','no_dock']]
        assert conditions.setdefault('settings',settings)==settings,name
        assert cfg['monitor'].split('@')[0]=='1440x900'
        active=metadata(root/'refresh.json')['modes']
        assert len(active)==1 and abs(active[0]['hz']-hz)<.5
        if cfg['case']!='latency':
            assert cfg['counters']
            perf=metadata(root/'perf.json')
            assert perf['machine']['inputMs']==1000//hz
    # Each time series is independent and must actually be interleaved.
    for scene in ('latency','prism_perf','performance'):
        group=inputs if scene=='latency' else [r for r in per_run if r['suite']==scene]
        starts={}
        for item in group:
            run=item['run']
            if run in starts:continue
            path=evidence/run
            if scene=='latency':
                t=metadata(path/'latency.json')['sparse'][0]['requested']
            else:t=metadata(path/'perf.json')['traces'][0]['t0']
            starts[run]=(t,item['release'])
        assert len(starts)>=4 and len(starts)%4==0,(scene,starts)
        order=[r for t,r in sorted(starts.values())]
        assert order==([*names,*names[::-1]]*(len(order)//4)),(scene,starts)
        conditions[scene]=[name for name,v in sorted(starts.items(),key=lambda x:x[1])]
    stages=defaultdict(dict)
    for row in read(folder,'performance'):
        assert float(row['refresh_hz'])==hz
        assert int(row['n'])>=2
        stages[row['suite'],row['stage']][row['release']]=row
    comparable=('cpu','paint_avg_ms','paint_p95_ms','paint_p99_ms','interval_avg_ms','interval_p95_ms','interval_p99_ms',
            'gap_pct','pss_MiB','rss_MiB','shell_vram_MiB','shell_gpu_pct','gpu_samples','device_gpu_pct','device_w')
    table=[]
    for (suite,stage),pair in stages.items():
        assert set(pair)==set(names),(hz,stage)
        a,b=(pair[x] for x in names)
        assert a['n']==b['n']
        item=dict(hz=hz,suite=suite,action=stage,runs_each=int(a['n']))
        for field in comparable:
            x,y=(float(row[field]) if row[field]!='NOT_RUN' else None for row in (a,b))
            item[field+'_before']=x
            item[field+'_after']=y
            item[field+'_diff']=number(y-x) if None not in (x,y) else None
        for side,row in [('before',a),('after',b)]:
            for k in ['cpu_min','cpu_max','requests','time_s','paints']:
                item[k+'_'+side]=row[k]
        if abs(item['cpu_diff'])>=3:
            print(hz,stage,'CPU diff',item['cpu_diff'],'paint p95 diff',item['paint_p95_ms_diff'])
        table.append(item)
    assert len(table)>=25
    print(hz,'Hz',len(seen),'runs',len(table),'scenarios')
    return table,conditions

def main(v):
    data=[]
    interleave={}
    for hz in (60,120):
        rows,conditions=inspect(hz,v)
        data.extend(rows)
        interleave[hz]=conditions
    assert Counter(r['action'] for r in data if r['hz']==60)==Counter(r['action'] for r in data if r['hz']==120)
    (bench/'sequence.json').write_text(json.dumps(interleave,indent=1)+'\n')
    export(bench/'comparison.csv',data)

if __name__=='__main__':main(sys.argv[1])
