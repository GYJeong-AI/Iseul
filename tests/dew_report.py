#!/usr/bin/python3
"""Matched-run summary. Never pool frame samples or substitute 0 for missing data."""
import argparse
import csv
import json
import statistics as st
from collections import defaultdict
from pathlib import Path

def read(path):
    return json.loads(path.read_bytes())

def pct(data,q):
    ordered=sorted(data)
    i=(len(ordered)-1)*q
    j=int(i)
    return ordered[j]+(ordered[min(j+1,len(data)-1)]-ordered[j])*(i-j)

def describe(values, hz=None):
    d=dict(median=st.median(values),p95=pct(values,.95),p99=pct(values,.99),
           worst=max(values),count=len(values),worstIndex=values.index(max(values)))
    if hz:
        for key,frames in [('overBudget',1),('over150pct',1.5),('over2frames',2)]:
            d[key]=100*sum(t>frames*1000/hz for t in values)/len(values)
    return d

def summarize(folder):
    assert read(folder/'run.json')['passed'],folder
    stats=read(folder/'dew-stats.json')
    trace=read(folder/'dew.json')
    env=read(folder/'environment.json')
    meter=read(folder/'dew-meter.json')
    assert stats['complete'] and trace['variant']==stats['variant'] and trace['run']==stats['run']
    assert not env['record'] and trace['starts'][1]['tag']=='test'
    assert all(s['bounds']==[183,91,1072,700] for s in trace['starts'])
    hz=trace['hz']
    assert hz==120 and read(folder/'refresh.json')['modes']==[
        dict(output='Meta-0',width=1440,height=900,hz=120)]
    assert bool(trace['renderNode'])!=meter['guestForcesSoftwareGL']
    cond=(env.get('snap_revision'),env.get('browser_version'),env['monitor'],env['scale'],
          env['scheme'],trace['binary'],trace['renderNode'],trace['plan'],env['native_gl'],
          env.get('detail'),env.get('record'),env.get('rounds'),env.get('gecko_markers',False))
    row={'variant':trace['variant'],'run':trace['run'],'folder':folder.name}
    for phase in ['idle','move','tabs','hidden','scroll','warmMove','warmTabs','stress','after']:
        if phase not in stats['phases']:continue
        ph=stats['phases'][phase]
        for role in ['firefox','shell']:
            for m in ['cpuPct','cpuSpanMs','pssMiB','pssSamples','pssDeltaMiB','rssMiB','rssPeakMiB',
                      'vramMiB','vramSamples','gpuPct','gpuSamples','fds','processes','cpuSkipped']:
                row[f'{phase}.{role}.{m}']=ph[role][m]
        for metric in ['gpuPct','usedMiB']:row[f'{phase}.board.{metric}']=ph['board'][metric]
    for tag in ['mapped','title']:row['startup.'+tag]=trace['starts'][1][tag]
    assert env['dew_plan']==trace['plan'] and env['dew_group']==trace['variant']
    assert env['dew_run']==trace['run']
    motion=trace['motion']
    if trace['plan']=='glide':
        assert 38300<=motion[-1][0]<=39000
        assert len(motion)>3000
    gaps=[b[0]-a[0] for a,b in zip(motion,motion[1:])]
    assert all(v>0 for v in gaps) and all(x[3] for x in motion)
    row['shell.worstAtMs']=motion[gaps.index(max(gaps))+1][0]
    for name,vals in [('shell',gaps),('input.title',[s['title'] for s in trace['switches']]),
                      ('input.paint',[s['paint'] for s in trace['switches']])]:
        if name!='shell':assert len(vals)==36
        row.update({name+'.'+k:v for k,v in describe(vals,hz if name=='shell' else None).items()})
    if trace['plan']=='soak':
        warm=trace['warmMotion']
        assert all(s[3] for s in warm) and len(trace['warmSwitches'])==36
        gaps=[b[0]-a[0] for a,b in zip(warm,warm[1:])]
        row.update({'warmMove.'+k:v for k,v in describe(gaps,hz).items()})
        for metric in ['title','paint','damage','contentPaint']:
            summary=describe([x[metric] for x in trace['warmSwitches']])
            row.update({'warmInput.'+metric+'.'+k:v for k,v in summary.items()})
        bursts=read(folder/'wheel.json')
        assert len(bursts)==12
        for kind in ('damage','paint'):
            intervals=[]
            for block in bursts:
                keys=block['keys']
                active=[v for v in block[kind] if keys[0]+50<=v<=keys[-1]]
                assert len(keys)==16 and len(active)>40
                intervals.extend(b-a for a,b in zip(active,active[1:]))
            row.update({'scroll.'+kind+'.'+k:v for k,v in describe(intervals,hz).items()})
    row['sampler.missed']=sum(stats['issues'].values())
    return row,cond

def write(path,rows):
    with path.open('w',newline='') as stream:
        out=csv.DictWriter(stream,fieldnames=list(rows[0]))
        out.writeheader()
        for row in rows:
            out.writerow({k:'NOT_RUN' if v is None else round(v,5) if isinstance(v,float) else v
                          for k,v in row.items()})

def main():
    p=argparse.ArgumentParser()
    p.add_argument('dest',type=Path)
    p.add_argument('runs',nargs='+',type=Path)
    p.add_argument('--partial',action='store_true')
    args=p.parse_args()
    rows,conditions=zip(*(summarize(folder) for folder in args.runs))
    assert len(set(conditions))==1,conditions
    groups=defaultdict(list)
    for r in rows:groups[r['variant']].append(r)
    if not args.partial:
        assert set(groups)=={'stock','aurora','iseul'}
        assert len({tuple(sorted(x['run'] for x in group)) for group in groups.values()})==1
    summary=[]
    for name,group in groups.items():
        assert len(group)==len({x['run'] for x in group})
        if not args.partial:assert len(group)>=3
        for m in list(group[0])[3:]:
            values=[r[m] for r in group if r[m] is not None]
            mid=st.median(values) if values else None
            summary.append(dict(variant=name,metric=m,runs=len(values),median=mid,
                minimum=min(values,default=None),maximum=max(values,default=None),
                mad=st.median(abs(v-mid) for v in values) if values else None))
    args.dest.mkdir(parents=True,exist_ok=True)
    write(args.dest/'runs.csv',rows)
    write(args.dest/'aggregate.csv',summary)
    (args.dest/'conditions.json').write_text(json.dumps(conditions[0],indent=1)+'\n')
    for name in ['stock','aurora','iseul']:
        if name not in groups:continue
        print(name,len(groups[name]),'runs')
        for m in ['startup.title','idle.firefox.cpuPct','tabs.firefox.cpuPct','move.shell.cpuPct',
                  'move.shell.vramMiB','shell.median','shell.p95','shell.p99','shell.over150pct',
                  'shell.worst','input.paint.median','input.paint.p95','input.paint.p99']:
            z=next(r for r in summary if r['variant']==name and r['metric']==m)
            print(m,' '.join('NOT_RUN' if z[k] is None else f'{z[k]:.3f}' for k in ['median','minimum','maximum']))
if __name__=='__main__':main()
