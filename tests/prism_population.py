#!/usr/bin/env python3
"""Cross-check the two balanced seven-widget runs and isolate extra clock queries."""
from statistics import median
import csv
import sys
from compare_release import export,number
from prism_audit import base,evidence,initial,read,sha
from prism_rate import out


def main(tag):
    versions={'v1':initial,tag:sha(base/f'build/variants/prism-{tag}/checksums.json')}
    instruments=['populated','populated-clock']
    order=[[('v1',1),(tag,1),(tag,2),('v1',2)],[(tag,3),('v1',3),('v1',4),(tag,4)]]
    cards=['calendar','todo','storage','folders','network','weather','music']
    stages=['none']+['one-'+s for s in cards]+['seven','populated-still','populated-quick','populated-video']
    cfg={}
    last=0
    data=[]
    for i,keys in enumerate(order):
        folder=out/instruments[i]
        with (folder/'runs.csv').open(encoding='utf-8-sig') as stream:
            table=list(csv.DictReader(stream))
        assert len(table)==len(stages)*4
        for k,(v,n) in enumerate(keys):
            root=evidence/f'prism-populated-{v}-120-{n}'
            env=read(root/'environment.json')
            assert env['native_gl'] and env['counters'] and not env['stock'] and not env['record']
            assert env['build_manifest']==versions[v] and read(root/'run.json')['passed']
            for key in ('wall','gnome','monitor','x11','scheme','scale','text_scale','display_scale',
                        'dense','names','no_dock','gsk','detail','case','minimal_services','blur'):
                assert cfg.setdefault(key,env[key])==env[key],key
            assert env['monitor']=='1440x900@120' and read(root/'refresh.json')['modes'][0]['hz']==120
            options=read(root/'integration-fixtures.json')
            assert options['forecasts']>=1 and options['queries']>=1 and options['players']==1
            assert options['order']==cards
            perf=read(root/'perf.json')
            assert perf['traces'][0]['t0']>last
            last=perf['traces'][-1]['t0']
            items=[r for r in table if r['run']==root.name]
            assert [r['stage'] for r in items]==stages
            for r in items:
                assert r['release']=='1.0.0-'+versions[v][:10] and float(r['refresh_hz'])==120
                if r['stage']=='populated-video': assert float(r['decoded_fps'])>12
                rec=dict(session=root.name,block=('ABBA','BAAB')[i],order=i*4+k+1,stage=r['stage'],
                         manifest=versions[v][:10],clock_queries=bool(i))
                for label in ('cpu','shell_cpu','engine_cpu','decoder_cpu','graphics_cpu','pss_MiB','rss_MiB',
                              'shell_vram_MiB','device_gpu_pct','device_w','graphics_MHz','memory_MHz','paint_p95_ms',
                              'interval_p95_ms','paints','decoded_fps','gpu_samples','shell_gpu_pct','time_s'):
                    rec[label]=float(r[label]) if r.get(label,'NOT_RUN')!='NOT_RUN' else None
                data.append(rec)
    results=[]
    for stage in stages:
        for version in versions.values():
            rows=[r for r in data if r['stage']==stage and r['manifest']==version[:10]]
            assert len(rows)==4
            result=dict(stage=stage,manifest=version[:10])
            for label in ('cpu','shell_cpu','engine_cpu','decoder_cpu','graphics_cpu','pss_MiB','rss_MiB',
                          'shell_vram_MiB','device_gpu_pct','device_w','graphics_MHz','memory_MHz','paint_p95_ms',
                          'paints','decoded_fps'):
                vals=[r[label] for r in rows if r[label] is not None]
                result[label]=number(median(vals)) if vals else None
                result[label+'_n']=len(vals)
            result['cpu_min']=min(r['cpu'] for r in rows)
            result['cpu_max']=max(r['cpu'] for r in rows)
            result['gpu_samples']=int(sum(r['gpu_samples'] or 0 for r in rows))
            results.append(result)
            print(stage,version[:10],*(result[k] for k in ('cpu','cpu_min','cpu_max','pss_MiB','paints','device_gpu_pct','graphics_MHz')))
    export(out/'populated-all.csv',data)
    export(out/'populated-summary.csv',results)


if __name__=='__main__':main(sys.argv[1])
