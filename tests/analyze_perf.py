#!/usr/bin/python3
"""Analyze matched GNOME sessions without including observer CPU as app CPU.

Reports are strictly descriptive. NVML process samples may be sparse: never
synthesize zero utilization or charge whole-card power to one application.
"""
import argparse,json,math,statistics
from pathlib import Path
from PIL import Image

BASE=Path(__file__).resolve().parents[1]
LOG=BASE/'evidence'

def load(root,key):return json.loads((root/(key+'.json')).read_text())

def mean(values):
    v=[n for n in values if n is not None and math.isfinite(n)]
    return round(statistics.fmean(v),4) if v else None

def quantiles(data):
    data=sorted(data)
    def q(r):
        return round(data[math.ceil(len(data)*r)-1],4) if data else None
    return dict(n=len(data),avg=mean(data),p50=q(.5),p95=q(.95),peak=q(1))

def drm_delta(samples,driver,field):
    # Integrate only when a given client and counter are present at BOTH
    # boundaries. A new descriptor cannot inherit the old one's baseline.
    rows=[line for line in samples if 'drm' in line]
    if len(rows)<2:return None
    def counters(row):
        return {(pid,dev):int(v[field].split()[0]) for pid,info in row['drm'].items() if info['role']=='shell'
                for dev,v in info['clients'].items() if v.get('drm-driver')==driver
                and v.get(field,'').endswith(' ns')}
    a,b=map(counters,(rows[0],rows[-1]))
    delta=[b[k]-a[k] for k in a.keys()&b.keys() if b[k]>=a[k]]
    if delta:return round(sum(delta)/(rows[-1]['ms']-rows[0]['ms'])/1e4,6)
    return None

def interaction(row):
    times=row['frames']
    positions=row.get('positions',[])
    differences=[round(b-a,4) for a,b in zip(times,times[1:])]
    assert all(n>0 for n in differences)
    active=differences
    if row['name']=='dock-motion':
        assert len(times)==len(positions)
        # Do not count deliberate waiting between show/hide cycles as a missed frame.
        active=[dt for i,dt in enumerate(differences) if .001<positions[i]<.999 and positions[i+1]!=positions[i]]
    return dict(frames=len(times),rawIntervals=quantiles(differences),activeIntervals=quantiles(active),
                callbackToPaint=quantiles(row['overhead']),paint=quantiles(row['paint']),
                onscreenFPS=None,decodeFPS=round(row['decoded']/row['secs'],2) if row['decoded'] else None)

def logical_screen(root,env):
    width,height=map(int,env["monitor"].split("@")[0].split("x"))
    factor=env["display_scale"] or 1
    logical=(round(width/factor),round(height/factor))
    assert not env.get("second")
    with Image.open(root/"desktop.png") as img:
        assert img.size in (logical,(width,height)),(img.size,logical)
    return [0,0,*logical]

def analyze(root):
    assert load(root,'run')['passed']
    env=load(root,'environment')
    info=load(root,'counters')
    perf=load(root,'perf')
    sensors=[json.loads(line) for line in (root/'sensors.jsonl').read_text().splitlines()]
    assert len(sensors)==info['count'] and all(x['ms']<y['ms'] for x,y in zip(sensors,sensors[1:]))
    offsets=[m['realtimeUs']/1e3-m['ms'] for m in sensors]
    # Align NVML's microsecond realtime clock to GLib/Python monotonic time
    # separately per read, rejecting discontinuous time rather than guessing.
    assert max(offsets)-min(offsets)<90
    samples={}
    for row,offset in zip(sensors,offsets):
        for pid,record in row.get('attributed',{}).items():
            if record['role']=='shell' and str(pid)==str(info['shell']):
                for p in record.get('busy',[]):
                    if 0<=p['gpuPct']<=100:samples[p['stamp']]=(p['stamp']/1e3-offset,p['gpuPct'])
    result={}
    for row in perf['traces']:
        start=row['t0']
        end=start+row['secs']*1e3
        span=[v for v in sensors if start<=v['ms']<end]
        assert len(span)>=7, row['name']
        board=[v.get('board',{}) for v in span]
        energy=[(v['ms'],v['board']['mJ']) for v in span if 'mJ' in v.get('board',{})]
        watts=None
        if len(energy)>=2 and energy[-1][1]>=energy[0][1]:
            watts=round((energy[-1][1]-energy[0][1])/(energy[-1][0]-energy[0][0]),4)
        gpu=[pct for ts,pct in samples.values() if start<=ts<end]
        vram=[v['vramBytes']/2**20 for x in span for pid,v in x.get('attributed',{}).items()
              if v['role']=='shell' and str(pid)==str(info['shell']) and 'vramBytes' in v]
        memory=[row['memory'],row['endMemory']]
        assert memory[0]['pss'] and memory[1]['pss']
        result[row['name']]=dict(seconds=row['secs'],cpu=round(row['cpu'],4),shellCPU=round(row['main'],4),
            pss=mean(m['pss']/1024 for m in memory),rss=mean(m['rss']/1024 for m in memory),
            private=mean(m['privateKb']/1024 for m in memory),
            shellPss=mean(m['all']['shell']['pss']/1024 for m in memory),
            samples=len(span),shellGpu=quantiles(gpu),shellMiB=quantiles(vram),
            boardGpu=mean(b.get('gpuPct') for b in board),boardPower=watts,
            boardMilliwatts=mean(b.get('mW') for b in board),
            graphicsClock=quantiles([b['graphicsMHz'] for b in board if 'graphicsMHz' in b]),
            memoryClock=quantiles([b['memoryMHz'] for b in board if 'memoryMHz' in b]),
            intelShellRenderPct=drm_delta(span,'i915','drm-engine-render'),
            observerMs=quantiles([v['acquisitionMs'] for v in span]),**interaction(row))
    logs=(root/'shell.log').read_text()
    return dict(experiment=root.name,version=env['test_version'],manifest=env['build_manifest'],
                legacy=env['legacy'],geometry=logical_screen(root,env),counter=info,
                rawStageTransform=perf['machine']['geometry'],
                devices=[s.split(': ',1)[-1] for s in logs.splitlines() if 'selected as primary' in s],
                rendererFlag=env['libgl_always_software'],scenarios=result)

def aggregate(results):
    first=results[0]
    assert all(x['version']==first['version'] and x['geometry']==first['geometry'] and
               x['rendererFlag']==first['rendererFlag'] and x['counter']['nvml']==first['counter']['nvml']
               and list(x['scenarios'])==list(first['scenarios']) for x in results)
    def summarize(rows):
        out={k:mean(row[k] for row in rows) for k in
            ('cpu','shellCPU','pss','rss','private','shellPss','boardPower','boardGpu',
             'intelShellRenderPct','frames','decodeFPS')}
        for key in ['activeIntervals','paint','callbackToPaint','shellGpu','shellMiB']:
            for p in ['p50','p95','avg']:
                out[key+'_'+p]=mean(v[key][p] for v in rows)
            out[key+'_count']=sum(v[key]['n'] for v in rows)
        return out
    all_data={}
    for legacy,tag in [(True,'v41'),(False,'next')]:
        subset=[r for r in results if r['legacy']==legacy]
        if not subset:continue
        assert all(r['manifest']==subset[0]['manifest'] for r in subset)
        all_data[tag]={k:summarize([item['scenarios'][k] for item in subset]) for k in first['scenarios']}
    return all_data

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('label')
    parser.add_argument('names',nargs='*')
    args=parser.parse_args()
    names=args.names or [args.label+'-'+tag for tag in ('v41-1','next-1','next-2','v41-2')]
    results=[analyze(LOG/name) for name in names]
    merged=aggregate(results)
    out=dict(conditions='per-run equal weight, two endpoints for PSS/RSS, energy divided by time for board, no imputed GPU zeroes',
             average=merged,runs=results)
    (LOG/(args.label+'-results.json')).write_text(json.dumps(out,indent=2))
    print('value pairs in',list(merged),'order')
    print('scenario          CPU(%)  PSS(MiB)  shellVRAM  GPU(samples)  board(W)  paintP95  intervalP95  overheadP95  decodedFPS')
    for key in results[0]['scenarios']:
        vals=[m[key] for m in merged.values()]
        def two(k):
            return '/'.join(f'{x[k]:.2f}' if x[k] is not None else '-' for x in vals)
        print(key.ljust(17),'  '.join(two(k) for k in (
            'cpu','pss','shellMiB_avg','shellGpu_avg','boardPower','paint_p95',
            'activeIntervals_p95','callbackToPaint_p95','decodeFPS')))
if __name__=='__main__':main()
