#!/usr/bin/python3
"""Bound the contribution of chrome style work to an observed first-tab delay.

Use the same Action → Payload matching as dew_latency. Merge intervals within
each marker category and count CPU deltas ending inside them only once. Stacked
categories can still overlap. Sample gaps and wall time are not CPU utilization.
"""
import argparse
from bisect import bisect_right
import csv
import gzip
import json
from pathlib import Path

from dew_latency import intervals
from dew_memory import collection_metrics
from dew_report import read, write


def clipped(segments, start, end):
    merged = []
    for left, right in sorted(segments):
        left, right = max(start, left), min(end, right)
        if right <= left:
            continue
        if merged and left <= merged[-1][1]:
            merged[-1] = (merged[-1][0], max(merged[-1][1], right))
        else:
            merged.append((left, right))
    return merged


def sample_clock(worker):
    table = worker['samples']
    ix = table['schema']
    times = []
    accumulated = [0]
    for event in table['data']:
        times.append(event[ix['time']])
        accumulated.append(accumulated[-1] + (event[ix['threadCPUDelta']] or 0))
    assert times and all(a <= b for a, b in zip(times, times[1:]))

    def statistics(start, end):
        lo, hi = bisect_right(times, start), bisect_right(times, end)
        stamps = [start, *times[lo:hi], end]
        return ((accumulated[hi] - accumulated[lo]) / 1e6, hi - lo,
                max(b - a for a, b in zip(stamps, stamps[1:])))

    return statistics


def collections(worker, zero, start, end, *, observed_segments=None):
    """Measure Gecko main thread GC/CC intervals, not a whole sliced cycle.

    GCMajor and CC can span unpaused activity between slices. Count only
    measured minor collections and actual slices, merging any overlap.
    """
    segments=[]
    observed=0
    markers=worker['markers']
    index=markers['schema']
    for entry in markers['data']:
        if entry[index['phase']]!=1 or len(entry)<=index['data']:
            continue
        event=entry[index['data']]
        if not event or event.get('type') not in ('GCMinor','GCSlice','CCSlice'):
            continue
        begin,stop=entry[index['startTime']],entry[index['endTime']]
        if begin is None or stop is None or stop<begin:
            continue
        observed+=1
        if begin<end and stop>zero:segments.append((begin,stop))
    if observed_segments is not None:
        observed_segments.extend(segments)
    def span(a,b):
        return sum(y-x for x,y in clipped(segments,a,b)) if observed else None
    return dict(geckoCollectionMarkers=observed,intersectionCount=len(segments) if observed else None,
                inputBeforePayloadGcMs=span(zero,start),payloadGcMs=span(start,end))


def bins(row,begin,end,clocks,segments):
    """Per-input timeline, including the last portion of the final 25 ms."""
    if end<=begin:
        raise ValueError('Expected a positive input interval')
    out=[]
    at=begin
    while at<end:
        until=min(at+25,end)
        stats={k:row[k] for k in ('folder','variant','run','primedTabs')}
        stats.update(startMs=at-begin,endMs=until-begin)
        for name,clock in clocks.items():
            cpu,n,gap=clock(at,until)
            stats[name+'CPUMs']=cpu if n else None
            stats[name+'Samples']=n
            stats[name+'MaxGapMs']=gap
        for name,items in segments.items():
            stats[name+'WallMs']=sum(y-x for x,y in clipped(items,at,until))
        out.append(stats)
        at=until
    return out


def inspect(folder, timeline=None):
    assert read(folder/'run.json')['passed']
    with (folder/'payloads.csv').open() as stream:
        event, = [r for r in csv.DictReader(stream) if r['kind']=='firstOpen']
    assert event['matches']=='1' and event['action']=='tabs'
    script = read(folder/'draw-events.json')
    burst = script['bursts'][int(event['segment'])]
    assert burst['keys'][1] > float(event['keyMs']) + float(event['inputToEndMs'])
    original = folder/'gecko.json'
    with (original.open('rb') if original.is_file() else gzip.open(folder/'gecko.json.gz', 'rb')) as raw:
        data = json.load(raw)
    assert data['meta']['sampleUnits']['threadCPUDelta']=='ns'
    chrome, = [p['innerWindowID'] for p in data['pages']
               if p.get('url')=='chrome://browser/content/browser.xhtml']
    main, = [t for t in data['threads'] if t['name']=='GeckoMain']
    comp, = [t for t in data['threads'] if t['name']=='Compositor']
    zero = burst['wall'] - data['meta']['startTime'] + float(event['keyMs'])
    # Recover original marker timestamps rather than rounded CSV boundaries.
    expected = zero + float(event['offsetMs'])
    (start, end), = [(a, b) for _, a, b, _ in intervals(comp, ['KeyPress Payload Presented'])
                     if abs(a - expected)<0.001 and abs((b-a)-float(event['payloadMs']))<0.001]
    row = dict(folder=folder.name,variant=event['variant'],run=event['run'],
               primedTabs=script.get('warmupTabs',0),offsetMs=start-zero,payloadMs=end-start,
               inputToEndMs=end-zero)
    clocks={'main':sample_clock(main),'compositor':sample_clock(comp)}
    for key, clock in clocks.items():
        cpu, n, gap = clock(start,end)
        row[key+'CPUMs'] = cpu
        row[key+'Samples'] = n
        row[key+'LongestGapMs'] = gap
    assert abs(row['mainCPUMs'] - float(event['geckoMainCPUMs'])) < 0.0001
    clock = clocks["main"]
    for key, name in [('chromeStyles','Styles'),('import','ChromeUtils.importESModule')]:
        segments = clipped(((a,b) for _,a,b,d in intervals(main, [name])
                            if name!='Styles' or (d or {}).get('innerWindowID')==chrome),
                           start,end)
        row[key+'WallMs'] = sum(b-a for a,b in segments)
        row[key+'CPUMs'] = sum(clock(a,b)[0] for a,b in segments)
    row['outsideChromeStylesMs'] = end-start-row['chromeStylesWallMs']
    markers=[]
    row.update(collections(main,zero,start,end,observed_segments=markers))
    # Reuse the same observer for the 15 seconds after the first sample.
    # This is an independent startup workload. Never combine its durations
    # with memory trials or infer an absence from a truncated recording.
    origin=round(data['meta']['startTime']*1000)
    trace=collection_metrics(data,origin,origin)
    first,last=trace['coverage']
    enough=first<1_000_000 and last-first>=15_000_000
    events=[e for e in trace['events'] if e['kind']=='GCMajor'
            and first<e['end']<=first+15_000_000]
    row.update(coverageFirstMs=first/1000,coverageLastMs=last/1000,
        first15Major=len(events) if enough else None,
        first15LoadEnd=sum(e.get('reason')=='LOAD_END' for e in events) if enough else None)
    if timeline is not None:
        # These categories can nest inside each other, including within the
        # payload. Never sum separate columns to infer time spent waiting.
        names={'Styles':'chromeStyles','ChromeUtils.importESModule':'module',
               'SubScript':'subscript','RefreshObserver':'observer'}
        spans={n:[] for n in names.values()}
        for name,x,y,body in intervals(main,names):
            if name=='Styles' and (body or {}).get('innerWindowID')!=chrome:
                continue
            if y>zero and x<end:spans[names[name]].append((x,y))
        spans['gcCc']=markers
        spans['payload']=[(start,end)]
        windows=bins(row,zero,end,clocks,spans)
        assert abs(sum(r['payloadWallMs'] for r in windows)-row['payloadMs'])<.0001
        if row['geckoCollectionMarkers']:
            assert abs(sum(r['gcCcWallMs'] for r in windows)-
                       row['inputBeforePayloadGcMs']-row['payloadGcMs'])<.0001
        timeline.extend(windows)
    return row


if __name__=='__main__':
    cli=argparse.ArgumentParser()
    cli.add_argument('dest',type=Path)
    cli.add_argument('runs',type=Path,nargs='+')
    args=cli.parse_args()
    timeline=[]
    rows = [inspect(folder,timeline) for folder in args.runs]
    assert len({r['primedTabs'] for r in rows})==1
    assert len({(r['variant'],r['run']) for r in rows})==len(rows)
    write(args.dest/'first-tabs.csv', rows)
    write(args.dest/'first-timeline.csv',timeline)
    for arm in ('stock','aurora','iseul'):
        worst=max((r for r in rows if r['variant']==arm),key=lambda r:r['payloadMs'])
        print(arm, worst['folder'], *(f"{worst[k]:.2f}" for k in
            ('payloadMs','mainCPUMs','chromeStylesWallMs','chromeStylesCPUMs','mainLongestGapMs')))
