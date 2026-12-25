#!/usr/bin/env python3
"""Distinguish private driver mappings, retained observations and actual owners.

The first two runs retain test records. The second pair emits each sample to
private JSONL and keeps no per-cycle assertion strings. Never read a live heap.
"""
import json
import statistics
import sys

from compare_release import export, mean, number
from prism_audit import base, evidence, initial, out, read, sha


def slope(rows,key):
    samples=[(a['cycle'],a[key]) for a in rows if a['cycle']>=25 and a[key] is not None]
    if len(samples)<2:return None
    x,y=zip(*samples)
    return number(statistics.linear_regression(x,y).slope)


def measure(v):
    builds={'v1':initial,v:sha(base/f'build/variants/prism-{v}/checksums.json')}
    periods=[]
    samples=[]
    summary=[]
    expected={}
    for driver,release in [('shell','v1'),('shell',v),('raw',v),('raw','v1')]:
        stream=driver=='raw'
        case='retention_'+driver
        root=evidence/(f'prism-retention-{driver}-{release}-'+('mapped' if stream else 'long'))
        env=read(root/'environment.json')
        assert env['case']==case and env['build_manifest']==builds[release] and read(root/'run.json')['passed']
        assert env['native_gl'] and env['detail'] and not env['record'] and not env['stock']
        # The first reference was captured before the opt-in service flag existed.
        if not stream and release=='v1':env.setdefault('minimal_services',False)
        for k in ('monitor','gnome','wall','scale','text_scale','names','scheme','no_dock','blur','dense','minimal_services'):
            assert env[k]==expected.setdefault(k,env[k]),(k,env[k])
        trace=read(root/'soak.json')
        owners=read(root/'owners.json')
        assert len(trace)==192 and [q['n'] for q in owners]==[1,2,3,*range(4,97,4)]
        if stream:
            for k,items in [('owners',owners),('soak',trace)]:
                assert [json.loads(s) for s in (root/(k+'.jsonl')).read_bytes().splitlines()]==items
        after=[r for r in trace if r['state']=='stopped']
        assert [a['index'] for a in after]==list(range(1,97))
        assert not any(r['workers'] or r['actors']['own'] for r in after)
        assert not any(r['holds'] for r in owners)
        label=dict(run=root.name,release=env['build_manifest'][:10],streamed=stream)
        rows=[]
        for r in after:
            m=r['memory']
            row=dict(**label,cycle=r['index'],elapsed_ms=number(r['elapsed']),rss_mib=number(m['rss']/1024),
                     pss_mib=number(m['pss']/1024),private_mib=number(m['private']/1024),
                     fds=r['fds']['count'],effects=r['actors']['effects'],threads=m['threads'])
            rows.append(row)
        periods.extend(rows)
        maps=[]
        for sample in owners:
            i=sample['n']
            pm=sample['pm']
            assert set(pm)<={'anon','heap','other','driver','library','memfd','js','stack'}
            total=sample.get('totals',{})
            kib=total.get('kib',{})
            def to_mib(field):
                if field in kib:return number(kib[field]/1024)
            def shared(item):
                return number((item.get('driver',0)+item.get('library',0))/1024)
            if stream:
                assert set(total)=={'dirty','pss','rss','kib'} and kib['Rss']>=kib['Pss']>0
                assert abs(kib['Pss_Anon']+kib['Pss_File']+kib['Pss_Shmem']-kib['Pss'])<4
            m=dict(**label,cycle=i,weak=sum(sample['holds'].values()),gc_kib=sample['gcBytes']/1024,
                malloc_kib=number(sample['mallocBytes']/1024),compartments=sample['compartmentCount'],
                private_anon_heap_mib=number((pm['heap']+pm['anon'])/1024),
                private_driver_mib=number(pm['driver']/1024),private_lib_mib=number(pm['library']/1024),
                private_lib_driver_mib=shared(pm),pss_lib_driver_mib=shared(total['pss']) if stream else None,
                rss_lib_driver_mib=shared(total['rss']) if stream else None,
                dirty_lib_driver_mib=shared(total['dirty']) if stream else None,
                rss_mib=to_mib('Rss'),pss_mib=to_mib('Pss'),
                pss_anon_mib=to_mib('Pss_Anon'),pss_file_mib=to_mib('Pss_File'),pss_shmem_mib=to_mib('Pss_Shmem'),
                shared_clean_mib=to_mib('Shared_Clean'),private_clean_mib=to_mib('Private_Clean'),
                private_dirty_mib=to_mib('Private_Dirty'),swap_pss_mib=to_mib('SwapPss'),
                prior_rollup_pss_mib=rows[i-1]['pss_mib'],prior_rollup_rss_mib=rows[i-1]['rss_mib'])
            maps.append(m)
        samples.extend(maps)
        stats=dict(**label,cycles=96,prior_refs=max(a['weak'] for a in maps),
            gc_kib_16=maps[6]['gc_kib'],gc_kib_96=maps[-1]['gc_kib'],gc_kib_slope=slope(maps,'gc_kib'))
        for metric in ['rss_mib','pss_mib','fds','effects','threads']:
            stats[metric+'_first10']=mean([a[metric] for a in rows[:10]])
            stats[metric+'_last10']=mean([a[metric] for a in rows[-10:]])
            stats[metric+'_slope']=slope(rows,metric)
        for key in ('private_anon_heap_mib','private_lib_driver_mib','pss_lib_driver_mib',
                    'rss_lib_driver_mib','dirty_lib_driver_mib','pss_anon_mib','pss_file_mib','private_dirty_mib'):
            g=[a[key] for a in maps if a['cycle']>=16 and a[key] is not None]
            stats[key+'_min']=min(g,default=None)
            stats[key+'_max']=max(g,default=None)
            stats[key+'_slope']=slope(maps,key)
        summary.append(stats)
        print(root.name,*(stats[k] for k in ['gc_kib_16','gc_kib_96','gc_kib_slope',
            'pss_mib_first10','pss_mib_last10','rss_mib_first10','rss_mib_last10',
            'pss_anon_mib_min','pss_anon_mib_max','pss_file_mib_min','pss_file_mib_max']))
    for name,records in [('memory',summary),('memory-samples',samples),('memory-cycles',periods)]:
        export(out/(name+'.csv'),records)


if __name__=='__main__':measure(sys.argv[1])
