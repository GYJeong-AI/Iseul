#!/usr/bin/python3
"""Measure Gecko UI document style work from the independent marker runs.

Use innerWindowID from the profile itself. Do not count content documents,
stack snapshots, start/end markers twice, or the browser warm-up. Do not
equate marker duration with processor time or scan-out latency.
"""
import argparse
import gzip
import json
from pathlib import Path
from collections import defaultdict
from statistics import median
from dew_report import pct,read,write


def measure(folder):
    run=read(folder/'dew.json')
    assert run['plan'] in ('paint','primed') and read(folder/'run.json')['passed']
    raw=folder/'gecko.json'
    with (raw.open('rb') if raw.exists() else gzip.open(folder/'gecko.json.gz','rb')) as f:
        data=json.load(f)
    chrome=[page['innerWindowID'] for page in data['pages']
            if page.get('url')=='chrome://browser/content/browser.xhtml']
    assert len(chrome)==1
    thread=next(t for t in data['threads'] if t['name']=='GeckoMain')
    stream=thread['markers']
    ix=stream['schema']
    series=[]
    open_reflow=defaultdict(list)
    for marker in stream['data']:
        name=thread['stringTable'][marker[ix['name']]]
        if name not in ('Styles','SetNeedStyleFlush','Reflow (sync)','Reflow (interruptible)'):continue
        detail=marker[ix['data']] if ix['data']<len(marker) else None
        if not detail or detail.get('innerWindowID')!=chrome[0]:continue
        start=marker[ix['startTime']]
        end=marker[ix['endTime']]
        phase=marker[ix['phase']]
        if phase==2:
            open_reflow[name].append(start)
            continue
        if phase==3:
            start=open_reflow[name].pop()
        elif phase==0:
            end=start
        elif phase!=1:
            raise ValueError('Unknown Gecko marker phase')
        assert end>=start
        series.append((name,start,end,{k:v for k,v in detail.items() if k not in ('stack','type','innerWindowID')}))
    assert all(not stack for stack in open_reflow.values())
    bursts=read(folder/'draw-events.json')['bursts']
    bucket=defaultdict(list)
    trace=[]
    for i,b in enumerate(bursts):
        start=b['wall']-data['meta']['startTime']
        key='wheel' if b['name'].startswith('wheel') else b['name']
        for name,t,stop,detail in series:
            if start<=t<start+b['duration']:
                trace.append(dict(burst=i,scenario=b['name'],marker=name,atMs=t-start,durationMs=stop-t,
                                  styled=detail.get('elementsStyled'),traversed=detail.get('elementsTraversed'),
                                  matched=detail.get('elementsMatched')))
                bucket[key].append((name,t,stop,detail))
    write(folder/'chrome-style.csv',trace)
    row=dict(variant=run['variant'],run=run['run'],folder=folder.name)
    for key in ('wheel','tabs','address'):
        items=bucket[key]
        styles=[(t2-t1,d) for m,t1,t2,d in items if m=='Styles']
        reflows=[t2-t1 for m,t1,t2,d in items if m.startswith('Reflow')]
        row[key+'.flushRequests']=sum(m=='SetNeedStyleFlush' for m,*_ in items)
        row[key+'.styles']=len(styles)
        row[key+'.styleMs']=sum(t for t,_ in styles)
        row[key+'.styleP95']=pct([t for t,_ in styles],.95) if styles else None
        for field in ('elementsTraversed','elementsStyled','elementsMatched','stylesShared','stylesReused'):
            row[key+'.'+field]=sum(d[field] for _,d in styles)
        row[key+'.reflows']=len(reflows)
        row[key+'.reflowMs']=sum(reflows)
        row[key+'.reflowP95']=pct(reflows,.95) if reflows else None
    assert row['tabs.styles']>0
    return row


def main():
    p=argparse.ArgumentParser()
    p.add_argument('out',type=Path)
    p.add_argument('runs',type=Path,nargs='+')
    args=p.parse_args()
    assert len({read(f/'dew.json')['plan'] for f in args.runs})==1
    rows=[measure(d) for d in args.runs]
    args.out.mkdir(parents=True,exist_ok=True)
    write(args.out/'style-runs.csv',rows)
    summary=[]
    for arm in ('stock','aurora','iseul'):
        group=[r for r in rows if r['variant']==arm]
        assert len(set(r['run'] for r in group))==len(group)>=3
        for field in list(group[0])[3:]:
            v=[r[field] for r in group if r[field] is not None]
            summary.append(dict(variant=arm,metric=field,median=median(v) if v else None,
                                min=min(v,default=None),max=max(v,default=None),runs=len(v)))
    write(args.out/'style.csv',summary)
    for item in summary:
        if item['metric'].endswith(('.styles','.elementsStyled','.styleMs','.reflows','.reflowMs')):
            print(item['variant'],item['metric'],*(round(v,3) for v in list(item.values())[2:5]))


if __name__=='__main__':main()
