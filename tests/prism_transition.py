#!/usr/bin/env python3
"""Measure native terminal resize transitions on the private output.

The VFR screen recording is asynchronous. A stage snapshot and a video
exposure are not necessarily from the same paint, so report both counts.
"""
import statistics
import subprocess
import sys

from analyze_cast import movie
from compare_release import export
from prism_audit import evidence, base, out, initial, read, sha
from prism_visual import pair

def values(folder, meta, ledger):
    assert (meta['width'], meta['height']) == (1440, 900)
    # Both window sizes cover this text-free square throughout restoration.
    side = 48
    data = subprocess.check_output([
        'ffmpeg','-nostdin','-v','error','-threads','2','-filter_threads','1',
        '-i',folder/'stage.mkv','-vf','crop=48:48:696:426,format=gray','-fps_mode','passthrough',
        '-f','rawvideo','-threads','1','-'])
    unit = side**2
    assert len(data) == unit * len(ledger)
    return [round(statistics.fmean(data[i:i+unit]),3) for i in range(0,len(data),unit)]


def evaluate(folder, manifest, reference):
    env = read(folder/'environment.json')
    assert env['build_manifest']==manifest and env['record'] and env['native_gl']
    assert read(folder/'run.json')['passed'] and reference==env['stock']
    trace=read(folder/'stage-trace.json')
    if reference:
        assert env['no_dock'] and env['case']=='terminal_transition'
        meta, ledger = movie(folder)
        terminal=read(folder/'terminal-transitions.json')
        assert len(terminal)==6
        for state in terminal:
            x,y,w,h=state['rect']
            assert x<696 and y<426 and x+w>744 and y+h>474
        controls=[(r['name'],r['alpha'],r['name']+'-'+str(r['alpha'])+'-restore') for r in terminal]
    else:
        meta=read(folder/'frames.json')
        ledger=read(folder/'frame-ledger.json')
        controls=[(app,3,app+'-liquid-maximize-full-release') for app in ('gnome-terminal','ptyxis')]
    readings=values(folder,meta,ledger)
    for app,alpha,action in controls:
        start=next(e['ms'] for e in meta['events'] if e['name']==action)
        # The last paint may predate the key if the maximized surface was still.
        prev=[i for i,t in enumerate(ledger) if t['ptsMs']<start]
        samples=[i for i,t in enumerate(ledger) if start<=t['ptsMs']<start+420]
        assert prev and samples,(action,start)
        baseline=readings[prev[-1]]
        minimum=min(samples,key=lambda i:readings[i])
        if reference:
            begin=next(e['time'] for e in trace['events'] if e['action']==action)
            measured=[f for f in trace['frames'] if begin<=f['time']<begin+450]
            snapshots=[f['snapshot'] for f in measured if f.get('snapshot',0)>0]
            peak=max(snapshots,default=0)
            count=len(snapshots)
        else:
            peak=count='NOT_RUN'
        yield dict(session=folder.name,manifest=manifest[:10],stock=reference,
            motion=not env['dense'],app=app,transparency_pct=alpha,
            output=env['monitor'],frames=len(samples),start_level=baseline,minimum=readings[minimum],
            decrease=round(max(0,baseline-readings[minimum]),3),
            last=readings[samples[-1]],frame_at_min=minimum,
            snapshot_paints=count,peak_snapshot=peak)


def main(v,stock):
    digest=sha(base/f'build/variants/prism-{v}/checksums.json')
    rows=[]
    for folder,manifest in zip(pair('terminal-buttons',v),(initial,digest),strict=True):
        rows.extend(evaluate(folder,manifest,False))
    for tag in stock:
        rows.extend(evaluate(evidence/f'prism-terminal-transition-{v}-{tag}',digest,True))
    for r in rows:
        print(r['session'],r['app'],r['transparency_pct'],r['decrease'],r['snapshot_paints'])
    if stock:export(out/'terminal-resize.csv',rows)

if __name__=='__main__':
    main(sys.argv[1],sys.argv[2:])
