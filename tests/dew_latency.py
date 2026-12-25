#!/usr/bin/python3
"""Pair lab inputs with compositor payload markers, preserving delayed events.

APZ timestamps are rounded to integer milliseconds. Allow 2 ms for this and
the difference between the desktop and Gecko time origins. Reject ambiguous
pairs. An absent payload is missing data, never a zero duration. Marker end
is a Firefox compositor event, not a client scan-out measurement.
"""
import argparse
from bisect import bisect_right
import gzip
import json
from pathlib import Path
from statistics import median
from dew_report import pct,read,write


def intervals(t,include):
    ix=t['markers']['schema']
    for row in t['markers']['data']:
        if row[ix['phase']]!=1:continue
        name=t['stringTable'][row[ix['name']]]
        if name in include:
            yield name,row[ix['startTime']],row[ix['endTime']],row[ix['data']] if ix['data']<len(row) else None


def measure(folder):
    info=read(folder/'dew.json')
    events=read(folder/'draw-events.json')
    assert info['plan'] in ('paint','primed') and read(folder/'run.json')['passed']
    assert events.get('warmupTabs',0)==(0 if info['plan']=='paint' else 2)
    source=folder/'gecko.json'
    with (source.open('rb') if source.exists() else gzip.open(folder/'gecko.json.gz','rb')) as f:
        a=json.load(f)
    main=next(t for t in a['threads'] if t['name']=='GeckoMain')
    comp=next(t for t in a['threads'] if t['name']=='Compositor')
    assert a['meta']['sampleUnits']['threadCPUDelta']=='ns'
    ix=main['samples']['schema']
    times=[]
    cumulative=[0]
    for row in main['samples']['data']:
        times.append(row[ix['time']])
        cumulative.append(cumulative[-1]+(row[ix['threadCPUDelta']] or 0))
    def cpu(x,y):
        return (cumulative[bisect_right(times,y)]-cumulative[bisect_right(times,x)])/1e6
    markers=list(intervals(comp,('KeyPress Payload Presented','APZScroll Payload Presented')))
    long=[]
    paired=[]
    tag=dict(variant=info['variant'],run=info['run'],folder=folder.name)
    chrome=[page['innerWindowID'] for page in a['pages']
            if page.get('url')=='chrome://browser/content/browser.xhtml']
    assert len(chrome)==1
    for seq,b in enumerate(events['bursts']):
        start=b['wall']-a['meta']['startTime']
        wheel=b['name'].startswith('wheel-')
        expected='APZScroll Payload Presented' if wheel else 'KeyPress Payload Presented'
        matches={}
        for name,t,stop,_ in markers:
            if name!=expected or not start-2<=t<start+b['duration']:continue
            j=bisect_right(b['keys'],t-start+2)-1
            if j<0 or t-start-b['keys'][j]>(23 if wheel else 180):continue
            matches.setdefault(j,[]).append((t,stop))
        for i,k in enumerate(b['keys']):
            if wheel:kind='wheel'
            elif b['name']=='address':kind='escape' if i%2 else 'address'
            else:kind='close' if i%2 else 'open' if i else 'firstOpen'
            row=dict(tag,segment=seq,action=b['name'],keyIndex=i,kind=kind,keyMs=k,
                     matches=len(matches.get(i,[])),offsetMs=None,payloadMs=None,inputToEndMs=None,
                     geckoMainCPUMs=None)
            if row['matches']==1:
                x,y=matches[i][0]
                row.update(offsetMs=x-start-k,payloadMs=y-x,inputToEndMs=y-start-k,geckoMainCPUMs=cpu(x,y))
            paired.append(row)
        if b['name']=='tabs':
            for name,x,y,d in intervals(main,('Styles','ChromeUtils.importESModule')):
                if not start<=x<start+b['duration'] or y-x<1000/120:continue
                if name=='Styles' and (d or {}).get('innerWindowID')!=chrome[0]:continue
                module=(d or {}).get('name','')
                if isinstance(module,int):module=main['stringTable'][module]
                long.append(dict(tag,marker=name,fromBurstMs=x-start,durationMs=y-x,
                    geckoMainCPUMs=cpu(x,y),elements=(d or {}).get('elementsStyled'),
                    resource=module if str(module).startswith('resource://') else ''))
    write(folder/'payloads.csv',paired)
    rows=[]
    for kind in ['wheel','firstOpen','open','close','address','escape']:
        items=[r for r in paired if r['kind']==kind]
        values=[r['payloadMs'] for r in items if r['matches']==1]
        rows.append(dict(tag,kind=kind,matched=len(values),total=len(items),
            ambiguous=sum(r['matches']>1 for r in items),median=median(values) if values else None,
            p95=pct(values,.95) if values else None,p99=pct(values,.99) if values else None,
            maximum=max(values,default=None),above33=sum(v>100/3 for v in values)))
    return rows,long


def main():
    p=argparse.ArgumentParser()
    p.add_argument('out',type=Path)
    p.add_argument('runs',nargs='+',type=Path)
    args=p.parse_args()
    assert len({read(f/'dew.json')['plan'] for f in args.runs})==1
    rows=[]
    long=[]
    for folder in args.runs:
        detail,outliers=measure(folder)
        rows+=detail
        long+=outliers
    args.out.mkdir(parents=True,exist_ok=True)
    write(args.out/'latency-runs.csv',rows)
    if long:write(args.out/'latency-long.csv',long)
    summary=[]
    for arm in ['stock','aurora','iseul']:
        for kind in ['wheel','firstOpen','open','close','address','escape']:
            cases=[r for r in rows if r['variant']==arm and r['kind']==kind]
            assert len(set(r['run'] for r in cases))==len(cases)>=3
            item=dict(variant=arm,kind=kind,matched=sum(r['matched'] for r in cases),
                      total=sum(r['total'] for r in cases),runs=len(cases))
            for col in ('median','p95','p99','maximum'):
                vals=[r[col] for r in cases if r[col] is not None]
                item[col]=(max(vals) if col=='maximum' else median(vals)) if vals else None
            summary.append(item)
            print(*(round(x,2) if isinstance(x,float) else x for x in item.values()))
    write(args.out/'latency.csv',summary)


if __name__=='__main__':main()
