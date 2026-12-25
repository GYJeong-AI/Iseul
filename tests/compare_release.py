#!/usr/bin/env python3
"""Summarise matched private Wayland runs without mistaking deliberate idle
periods for dropped frames or whole-device samples for a process's usage.
Usage: python3 -B tests/compare_release.py OUTDIR RUN1 RUN2 ..."""
import csv, json, math, statistics, sys
from pathlib import Path
from analyze_perf import analyze, load

def number(x):
    return round(x,4) if x is not None else None
def mean(data):
    a=[v for v in data if v is not None]
    return number(statistics.mean(a)) if a else None
def pct(data,k):
    return number(sorted(data)[math.ceil(len(data)*k)-1]) if data else None

def export(out,lines):
    out.parent.mkdir(parents=True,exist_ok=True)
    with out.open('w',newline='',encoding='utf-8-sig') as stream:
        w=csv.DictWriter(stream,fieldnames=list(lines[0]),restval='NOT_RUN')
        w.writeheader()
        for row in lines:w.writerow({k:v if v is not None else 'NOT_RUN' for k,v in row.items()})

def report(out,paths):
    out.mkdir(exist_ok=True,parents=True)
    seen={}
    groups={}
    raw=[]
    for root in paths:
        data=analyze(root)
        env=load(root,'environment')
        assert load(root,'run')['passed'] and not env['stock'] and env['native_gl'] and env['counters'],root
        scene=env['case']
        gen='1.0.0-'+env['build_manifest'][:10]
        conditions=[env[k] for k in ('wall','monitor','x11','scale','second','scheme','text_scale','detail','display_scale','record','native_gl','counters','names','dense','blur','no_dock','gsk','gnome')]
        conditions.extend([data['version'],data['geometry'],data['counter']['nvml'],data['rendererFlag']])
        assert conditions==seen.setdefault(scene,conditions),'inconsistent scene conditions '+scene
        assert not env['record'] and not env['legacy']
        hz=float((env['monitor']+'@60').split('@')[1])
        stock=load(root,'perf')
        actual=stock['machine'].get('refresh')
        if actual is not None:assert abs(actual-hz)<.5,root
        elif hz>=100:raise RuntimeError('missing display mode '+root.name)
        names=[r['name'] for r in stock['traces']]
        assert names==seen.setdefault(scene+'-stages',names)
        (root/'observations.json').write_text(json.dumps(data,ensure_ascii=False,indent=1)+'\n')
        for obs in stock['traces']:
            n=obs['name']
            raw_stats=data['scenarios'][n]
            frames=obs['frames']
            intervals=[q-p for p,q in zip(frames,frames[1:])]
            # The monitor is virtual. Only evaluate regular, continuous high-rate
            # movement. A passive client or timer-driven widget need not repaint.
            continuous=n in ('window-motion','osd-moving','banner-motion','volume-drag','window-spread','window-dense')
            gaps=sum(v>1500/hz for v in intervals) if continuous else None
            a=obs['begin']
            b=obs['finish']
            def cpu(process):
                if process not in a or process not in b:return None
                return number(100*(b[process]['ticks']-a[process]['ticks'])/obs['secs'])
            sampler=raw_stats['shellGpu']
            row=dict(suite=scene,stage=n,release=gen,run=root.name,refresh_hz=actual,
                time_s=number(obs['secs']),requests=len(obs['requests']),cpu=raw_stats['cpu'],
                shell_cpu=raw_stats['shellCPU'],engine_cpu=cpu('engine'),graphics_cpu=cpu('graphics'),
                decoder_cpu=cpu('decoder'),pss_MiB=raw_stats['pss'],shell_pss_MiB=raw_stats['shellPss'],
                rss_MiB=raw_stats['rss'],shell_gpu_pct=sampler['avg'],gpu_samples=sampler['n'],intel_shell_pct=raw_stats['intelShellRenderPct'],
                shell_vram_MiB=raw_stats['shellMiB']['avg'],device_gpu_pct=raw_stats['boardGpu'],
                device_w=raw_stats['boardPower'] if raw_stats['boardPower'] is not None else
                    number(raw_stats['boardMilliwatts']/1000) if raw_stats['boardMilliwatts'] else None,
                graphics_MHz=raw_stats['graphicsClock']['avg'],graphics_p50_MHz=raw_stats['graphicsClock']['p50'],
                memory_MHz=raw_stats['memoryClock']['avg'],observer_ms=raw_stats['observerMs']['avg'],
                paints=len(frames),paint_avg_ms=mean(obs['paint']),paint_p95_ms=pct(obs['paint'],.95),
                paint_p99_ms=pct(obs['paint'],.99),interval_avg_ms=mean(intervals),
                interval_p95_ms=pct(intervals,.95),interval_p99_ms=pct(intervals,.99),
                gap_threshold_ms=number(1500/hz),gaps_over_threshold=gaps,gap_pct=number(100*gaps/len(intervals)) if continuous and intervals else None,
                action_paint_avg_ms=mean(obs['overhead']),action_paint_p95_ms=pct(obs['overhead'],.95),
                decoded_fps=raw_stats['decodeFPS'],sensor_samples=raw_stats['samples'],private_MiB=raw_stats['private'])
            groups.setdefault((scene,n,gen),[]).append(row)
            raw.append(row)
    export(out/'runs.csv',raw)
    summary=[]
    for (suite,stage,gen),g in groups.items():
        agg=dict(suite=suite,stage=stage,release=gen,n=len(g))
        for k in list(g[0])[4:]:
            samples=[r[k] for r in g if r[k] is not None]
            agg[k]=number(statistics.median(samples)) if samples else None
        agg.update(cpu_min=min(r['cpu'] for r in g),cpu_max=max(r['cpu'] for r in g))
        summary.append(agg)
    export(out/'performance.csv',summary)
    (out/'benchmarks.json').write_text(json.dumps(dict(conditions=seen,summary=summary,runs=raw),ensure_ascii=False,indent=1)+'\n')
    for (scene,stage) in dict.fromkeys(k[:2] for k in groups):
        chosen=sorted((r for r in summary if r['stage']==stage and r['suite']==scene),key=lambda row:not row['release'].endswith('33ebacf375'))
        print(stage,*(str(r['n'])+'x '+str(r['cpu'])+' / '+str(r['paint_p95_ms']) for r in chosen))
if __name__=='__main__':
    report(Path(sys.argv[1]),[Path(a) for a in sys.argv[2:]])

