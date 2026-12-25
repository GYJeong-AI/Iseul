#!/usr/bin/python3
"""Summarize isolated hardware Gecko markers, client damage and stage paints.

These series answer different questions. Renderer markers indicate work in
Firefox. Damage is client content arriving at Mutter. A stage can be painted
for other actors too. None of these timings is a physical display timestamp.
"""
import argparse
import json
import hashlib
import gzip
import statistics as st
from collections import defaultdict
from pathlib import Path
from dew_report import describe,read,write

def inspect(folder):
    env=read(folder/'environment.json')
    assert read(folder/'run.json')['passed'] and env['dew_plan'] in ('paint','primed','replay') and not env['record']
    task=read(folder/'dew.json')
    assert task['hz']==120 and task['renderNode']
    assert task['starts'][0]['bounds']==[183,91,1072,700]
    record=read(folder/'draw-events.json')
    assert record.get('warmupTabs',0)==(0 if task['plan']=='paint' else 2)
    assert task['plan']==env['dew_plan'] and task['variant']==env['dew_group'] and task['run']==env['dew_run']
    phases=record['bursts']
    assert [p['name'] for p in phases]==['wheel-down','wheel-up']*2+['tabs','address']
    raw=folder/'gecko.json'
    compressed=folder/'gecko.json.gz'
    if task['plan']=='replay':
        assert not (raw.exists() or compressed.exists() or (folder/'draw-markers.json').exists())
        data=None
    elif raw.exists() or compressed.exists():
        with (raw.open('rb') if raw.exists() else gzip.open(compressed,'rb')) as stream:
            content=stream.read()
        checksum=hashlib.sha256(content).hexdigest()
        profile=json.loads(content)
        del content
        thread=next(t for t in profile['threads'] if t['name']=='Renderer')
        markers=thread['markers']
        schema=markers['schema']
        assert 'nostacksampling' in profile['meta']['configuration']['features']
        # One NumDrawCalls marker per reported WebRender frame. Preserve
        # times within each burst before folding them into statistics.
        calls=[m[schema['startTime']] for m in markers['data']
               if thread['stringTable'][m[schema['name']]]=='NumDrawCalls']
        assert calls and calls==sorted(calls)
        # The private profiler's meta.startTime and GLib real-time use Unix ms.
        data=dict(sha256=checksum,marker='NumDrawCalls',
                  origin=profile['meta']['startTime'],settings=profile['meta']['configuration'],times=calls)
        (folder/'draw-markers.json').write_text(json.dumps(data,indent=1)+'\n')
        del profile
    else:
        data=read(folder/'draw-markers.json')
    row=dict(variant=task['variant'],run=task['run'],folder=folder.name)
    sequences=defaultdict(list)
    events=[]
    for index,b in enumerate(phases):
        # All four bursts use the same steady input window. Do not bridge
        # intentional pauses, deceleration or the gaps between input bursts.
        keys=b['keys']
        metrics={}
        if data:
            start=b['wall']-data['origin']
            metrics['renderer']=[t-start for t in data['times'] if start<=t<start+b['duration']]
        metrics.update(damage=b['damage'],stage=b['paint'])
        assert all(a<=c for a,c in zip(keys,keys[1:]))
        for kind,ts in metrics.items():
            if b['name'].startswith('wheel'):
                assert len(keys)==16
                active=[t for t in ts if keys[0]+50<=t<=keys[-1]]
                assert len(active)>40,(folder,kind,index,len(active))
                intervals=[c-a for a,c in zip(active,active[1:])]
                sequences['scroll.'+kind].extend(intervals)
                for t,val in zip(active[1:],intervals):
                    events.append(dict(burst=index,scenario=b['name'],series=kind,timeMs=t,intervalMs=val))
            else:
                # Successive tab or URL-bar key presses are > 350 ms apart.
                # Measure only the first update within this input's own span.
                for key,until in zip(keys,keys[1:]+[b['duration']]):
                    first=next((t for t in ts if key<=t<until),None)
                    if first is not None:
                        sequences[b['name']+'.'+kind].append(first-key)
                    events.append(dict(burst=index,scenario=b['name'],series=kind,timeMs=key,
                                       intervalMs=None if first is None else first-key))
    write(folder/'draw-series.csv',events)
    for key,values in sequences.items():
        assert all(x>=0 for x in values)
        row.update({key+'.'+k:v for k,v in describe(values,120 if key.startswith('scroll.') else None).items()})
    return row

def main():
    p=argparse.ArgumentParser()
    p.add_argument('dest',type=Path)
    p.add_argument('runs',nargs='+',type=Path)
    args=p.parse_args()
    args.dest.mkdir(parents=True,exist_ok=True)
    plans={read(f/'dew.json')['plan'] for f in args.runs}
    assert len(plans)==1
    label='unprofiled' if 'replay' in plans else 'gecko'
    conditions={tuple(read(f/'environment.json').get(k) for k in
        ('monitor','scale','scheme','record','snap_revision','browser_version','browser_nvidia',
         'test_version','text_scale','blur','native_gl','detail','stock','no_dock')) for f in args.runs}
    assert len(conditions)==1
    rows=[inspect(folder) for folder in args.runs]
    write(args.dest/(label+'-runs.csv'),rows)
    groups=defaultdict(list)
    for row in rows:groups[row['variant']].append(row)
    out=[]
    for group,items in groups.items():
        assert len(set(r['run'] for r in items))==len(items)
        for key in list(items[0])[3:]:
            samples=[r[key] for r in items]
            out.append(dict(variant=group,metric=key,median=st.median(samples),minimum=min(samples),
                            maximum=max(samples),runs=len(samples)))
            if key in ['scroll.renderer.median','scroll.renderer.p95','scroll.renderer.p99',
                       'scroll.renderer.over150pct','scroll.damage.p95','scroll.stage.p95',
                       'tabs.damage.median','tabs.damage.p95','tabs.damage.count','address.damage.count']:
                print(group,key,round(st.median(samples),3))
    write(args.dest/(label+'.csv'),out)
if __name__=='__main__':main()
