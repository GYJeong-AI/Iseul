#!/usr/bin/python3
"""Keep the strict weak-reference probe separate from release of real resources."""
import json
import statistics
import sys
from compare_release import export
from prism_audit import base, evidence, out, sha, read, platform, initial

scenarios = {'panel_release','panel_older','panel_cleanup','panel_owners','panel_detach'}


def panel(v):
    manifest=sha(base/f'build/variants/prism-{v}/checksums.json')
    graph=[]
    probes=[]
    detach=[]
    snapshots=[]
    for envfile in sorted(evidence.glob('prism-panel-*/environment.json')):
        env=read(envfile)
        folder=envfile.parent
        case=env['case']
        label=env.get('build_manifest')
        if label not in (manifest,initial) or case not in scenarios:continue
        assert env['name']==folder.name
        if not (folder/'run.json').exists():continue
        outcome=read(folder/'run.json')
        common=dict(run=folder.name,manifest=label[:10],platform=platform(env),gnome=env['gnome'],
                    bare=bool(env['detail']),no_dock=env['no_dock'],
                    status='PASS' if outcome['passed'] else 'FAIL')
        if case=='panel_detach':
            data=read(folder/'detach.json')
            assert data['native']==common['bare']
            rows=data['rows']
            settled=data['settled']
            for r in rows:
                dead=r['dead']
                ledgers=['timers','cleanup','feeds','menus','watchers','cards','sliders','arrows','pending']
                row=dict(**common,cycle=r['cycle'],opened=r['opened'],detached_ms=round(r['ms'],3),
                         metrics=dead['metrics'],shortcut=dead['shortcut'],deferred=r.get('deferred'),
                         first_paint_ms=round(r['paintMs'],3) if 'paintMs' in r else None,
                         released_at_disable=r.get('viewsReleased'),visible_at_disable=r.get('visibleWhileDeferred'),
                         surfaces=sum(x for k,x in dead.items() if k.startswith('surface')),
                         telemetry=r['activeFeeds'],extra_telemetry=r['extraFeeds'],owners=r['owners'],
                         owners_ended=r['ended'],roles_released=r['detached'],menus_ok=r['manager'],
                         active=r['active'],blocked=r['bannerBlocked'],weak_paths=r['weakObjects'],
                         **{k:r[k] for k in ledgers})
                detach.append(row)
                if outcome['passed']:
                    assert row['metrics']==row['shortcut']==1
                    assert row['surfaces']==(0 if data['native'] else 3)
                    assert row['telemetry']==int(not data['native']) and row['extra_telemetry']==0
                    assert all(row[k] for k in ['owners_ended','roles_released','menus_ok'])
                    assert not row['active'] and not row['blocked'] and not any(row[k] for k in ledgers)
            if outcome['passed']:
                assert len(rows)==data['rounds'] and settled and not settled[-1]['live']
            if env.get('names') and (folder/'panel-roots.json').is_file():
                paths=read(folder/'panel-roots.json')
                assert sum(paths['shortest'].values())==paths['markers']
                for path,n in paths['shortest'].items() or [('none',0)]:
                    assert not any(c in path for c in ('0x','/home/','/tmp/'))
                    graph.append(dict(**common,markers=paths['markers'],chain=path,observed=n,
                                      groups_after_collection=len(settled[-1]['live'])))
            counts=[len(r['live']) for r in settled]
            probes.append(dict(**common,probe=case,cycles=len(rows),during_peak=None,
                after_first=counts[0] if counts else None,after_last=counts[-1] if counts else None,
                last_probe_ms=round(settled[-1]['ms'],2) if settled else None,
                opened=sum(int(r['opened']) for r in rows),data_sha=sha(folder/'detach.json')))
        else:
            rows=read(folder/'buttons.json')
            extra=folder/'settled.json'
            settled=read(extra) if extra.exists() else []
            if outcome['passed']:
                assert len(rows)==15
                assert len({r['menus'] for r in rows})==1
                if case in ('panel_older','panel_release'):assert not settled[-1]['remaining']
            during=[max(r['holds'].values(),default=0) for r in rows]
            counts=[len(r['remaining']) for r in settled]
            probes.append(dict(**common,probe=case,cycles=len(rows),during_peak=max(during),
                after_first=counts[0] if counts else None,after_last=counts[-1] if counts else None,
                last_probe_ms=round(settled[-1]['ms'],2) if settled else None,
                opened=(len(rows)+2)//3 if case in ('panel_older','panel_release') else 0,
                data_sha=sha(folder/'buttons.json')))
        for i,r in enumerate(settled):
            alive=r['live'] if case=='panel_detach' else r['remaining']
            snapshots.append(dict(run=folder.name,probe=i+1,ms=round(r['ms'],3),groups=len(alive),
                affected=' '.join(str(g.get('cycle',g.get('index'))) for g in alive)))
        last=probes[-1]
        print(folder.name,common['status'],last['cycles'],last['during_peak'],last['after_last'],last['last_probe_ms'])
    if graph:export(out/'panel-graph.csv',graph)
    if probes:export(out/'panel-lifetime.csv',probes)
    if snapshots:export(out/'panel-collection.csv',snapshots)
    if detach:export(out/'panel-detach.csv',detach)


def heap(v):
    manifest=sha(base/f'build/variants/prism-{v}/checksums.json')
    summaries=[]
    snapshots=[]
    cases=[(k,v,manifest,False) for k in ['', '-widgets', '-dock', '-inside', '-panel','-paper']]
    for suffix in ('','-widgets'):
        cases.extend([(suffix,'v1',initial,False),(suffix,v,manifest,True)])
    settings={}
    for segment,tag,expected,off in cases:
        root=evidence/(f'prism-heap{segment}-{tag}'+('-control' if off else ''))
        if not (root/'run.json').exists() and '--partial' in sys.argv:continue
        env=read(root/'environment.json')
        assert read(root/'run.json')['passed'] and env['build_manifest']==expected and bool(env['stock'])==off
        for key in ('monitor','gnome','wall','native_gl','detail','no_dock','minimal_services','scale','text_scale'):
            assert env[key]==settings.setdefault(key,env[key]),(root,key)
        series=read(root/'counts.json')
        assert [s['i'] for s in series]==list(range(1,33))
        for row in series:
            snapshots.append(dict(run=root.name,cycle=row['i'],js_bytes=row['gcBytes'],
                                  malloc_bytes=row['mallocBytes']))
        gc=[s['gcBytes'] for s in series]
        summary=dict(run=root.name,manifest=expected[:10],disabled_during_loop=off,cycles=len(series),
            slope_bytes_per_cycle_17_32=round(statistics.linear_regression(range(17,33),gc[16:]).slope,1))
        for i in [4,16,32]:
            ctrs=read(root/f'cells-{i}.json')['counts']
            summary.update({f'js_bytes_{i}':gc[i-1], f'all_cells_{i}':sum(ctrs.values()),
                            f'gobjects_{i}':ctrs.get('GObject_Object',0),f'functions_{i}':ctrs.get('Function',0)})
        print(root.name,gc[3],gc[15],gc[-1],summary['slope_bytes_per_cycle_17_32'])
        summaries.append(summary)
    export(out/'heap.csv',summaries)
    export(out/'heap-samples.csv',snapshots)
    root=evidence/f'prism-retention-raw-{v}'
    if (root/'run.json').exists():
        assert read(root/'run.json')['passed'] and read(root/'environment.json')['build_manifest']==manifest
        points=[json.loads(row) for row in (root/'owners.jsonl').read_bytes().splitlines()]
        assert all(not row['holds'] for row in points)
        export(out/'retention-raw.csv',[dict(run=root.name,cycle=row['n'],holds=sum(row['holds'].values()),
            js_bytes=row['gcBytes'],malloc_bytes=row['mallocBytes'],compartments=row['compartmentCount']) for row in points])


def soak(v):
    series=[]
    options={}
    for tag,target in [('v1',initial),(v,sha(base/f'build/variants/prism-{v}/checksums.json'))]:
        root=evidence/f'prism-retention-shell-{tag}-long'
        env=read(root/'environment.json')
        assert read(root/'run.json')['passed'] and env['build_manifest']==target
        for name in ['case','native_gl','detail','monitor','gnome','wall','scale','text_scale','names','scheme']:
            assert env[name]==options.setdefault(name,env[name]),name
        points=read(root/'soak.json')
        gc=read(root/'owners.json')
        assert len(points)==192 and gc[-1]['n']==96
        for state in ['running','stopped']:
            rows=[r for r in points if r['state']==state]
            assert [r['index'] for r in rows]==list(range(1,97))
            if state=='stopped':assert all(not r['actors']['own'] and not r['workers'] for r in rows)
            elapsed=round(rows[-1]['elapsed']/1000,3)
            summary=dict(run=root.name,manifest=target[:10],state=state,cycles=len(rows),seconds=elapsed,
                         prior_weak_refs_peak=max(sum(row['holds'].values()) for row in gc) if state=='stopped' else None,
                         gc_bytes_16=next(row['gcBytes'] for row in gc if row['n']==16) if state=='stopped' else None,
                         gc_bytes_96=gc[-1]['gcBytes'] if state=='stopped' else None,
                         actors_peak=max(r['actors']['own'] for r in rows),
                         workers_peak=max(len(r['workers']) for r in rows))
            for metric,data in [('pss_mib',[r['memory']['pss']/1024 for r in rows]),
                                ('rss_mib',[r['memory']['rss']/1024 for r in rows]),
                                ('fds',[r['fds']['count'] for r in rows]),
                                ('threads',[r['memory']['threads'] for r in rows]),
                                ('effects',[r['actors']['effects'] for r in rows])]:
                summary[metric+'_first10']=round(statistics.mean(data[:10]),3)
                summary[metric+'_last10']=round(statistics.mean(data[-10:]),3)
                summary[metric+'_slope_25_96']=round(statistics.linear_regression(range(25,97),data[24:]).slope,4)
            print(root.name,state,summary['prior_weak_refs_peak'],summary['pss_mib_first10'],
                  summary['pss_mib_last10'],summary['pss_mib_slope_25_96'])
            series.append(summary)
    export(out/'lifecycle.csv',series)


if __name__=='__main__':
    panel(sys.argv[1])
    if '--panel-only' not in sys.argv:heap(sys.argv[1])
    if '--long' in sys.argv:soak(sys.argv[1])
