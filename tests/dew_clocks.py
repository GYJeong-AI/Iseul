#!/usr/bin/python3
"""GPU frequency sensitivity analysis. No clock or power policy changes.

The observed full-speed state is a CLI input, not a requested hardware
setting. Keep mixed-clock runs in the main report. Only compare entirely
stable movement windows and separately mark local stable-clock subwindows.
"""
import argparse
import collections
import statistics as st
from pathlib import Path
from dew_report import read,write
from dew_stats import read_events
import json


def mean(data):
    return st.fmean(data) if data else None


def phase_report(folder,clocks):
    events=[event for event in read_events(folder) if 'phase' in event]
    driver=read(folder/'dew-meter.json')
    stats=read(folder/'dew-stats.json')
    assert read(folder/'run.json')['passed'] and stats['nvmlClockAligned']
    with (folder/'dew-meter.jsonl').open() as src:
        samples=[r for r in map(json.loads,src) if 'board' in r]
    busy={}
    for r in samples:
        for pid,proc in r.get('gpu',{}).items():
            for m in proc.get('busy',[]):
                if not 0<=m['gpuPct']<=100:continue
                key=proc['role'],pid,m['stamp']
                busy[key]=(m['stamp']-r['wall']+r['gpuT'],m['gpuPct'])
    def matches(d):
        return (d['graphicsMHz'],d['memoryMHz'])==clocks
    for a,b in zip(events,events[1:]):
        if a['phase'] not in ('move','warmMove','tabs','warmTabs','scroll','idle','hidden'):continue
        start,end=a['t'],b['t']
        local=[r for r in samples if start<=r['gpuT']<end]
        board=[r['board'] for r in local]
        def steady(time):
            # Reject phase boundaries, short dwells and frequency transitions.
            if not start+1_000_000<=time<=end-500_000:return False
            window=[r for r in local if time-1_000_000<=r['gpuT']<time+500_000]
            return len(window)>=2 and all(matches(r['board']) for r in window)
        fixed=[r['board'] for r in local if steady(r['gpuT'])]
        row={'variant':stats['variant'],'run':stats['run'],'folder':folder.name,
             'phase':a['phase'],'samples':len(board),'clockSamples':sum(map(matches,board)),
             'allFixed':bool(board) and all(map(matches,board)),'steadySlices':len(fixed)}
        for name in ['graphicsMHz','memoryMHz','gpuPct','mW']:
            row['board.'+name]=mean([d[name] for d in board])
            row['steady.board.'+name]=mean([d[name] for d in fixed])
        for role in ('firefox','shell'):
            observations=[(ts,v) for (kind,_,_),(ts,v) in busy.items() if kind==role and start<=ts<end]
            regular=[v for _,v in observations]
            active=[v for ts,v in observations if steady(ts)]
            row[role+'.gpuPct']=mean(regular)
            row[role+'.reports']=len(regular)
            row['steady.'+role+'.gpuPct']=mean(active)
            row['steady.'+role+'.reports']=len(active)
            assert len(regular)==stats['phases'][a['phase']][role]['gpuSamples']
        yield row


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('dest',type=Path)
    parser.add_argument('runs',nargs='+',type=Path)
    parser.add_argument('--mhz',type=int,nargs=2,required=True,help='GPU and memory clock for comparison')
    a=parser.parse_args()
    rows=[row for f in a.runs for row in phase_report(f,tuple(a.mhz))]
    a.dest.mkdir(parents=True,exist_ok=True)
    write(a.dest/'clocks.csv',rows)
    grouped=collections.defaultdict(list)
    for row in rows:grouped[row['phase'],row['variant']].append(row)
    for (phase,arm),group in sorted(grouped.items()):
        if phase not in ('move','warmMove','scroll'):continue
        def summary(col,seq):
            values=[r[col] for r in seq if r[col]!=None]
            return (len(values),round(st.median(values),2)) if values else 'NOT_RUN'
        fixed=[r for r in group if r['allFixed']]
        print(phase,arm,'Shell active samples, median of run means:',
              'all',summary('shell.gpuPct',group),'all fixed',summary('shell.gpuPct',fixed),
              'stable spans',summary('steady.shell.gpuPct',group),
              'board on stable spans',summary('steady.board.gpuPct',group))

if __name__=='__main__':main()
