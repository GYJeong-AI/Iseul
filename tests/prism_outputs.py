#!/usr/bin/python3
"""Report only virtual output transitions and de-identified actor families."""
import re
import sys
from collections import Counter,defaultdict
from prism_audit import base,evidence,out,read,sha,initial
from compare_release import export

families={'Gjs_status_doNotDisturb_Indicator':'dnd','Gjs_status_system_Indicator':'power',
          'appIcons_DockShowAppsIcon':'dock_grid','appIcons_DockAppIcon':'dock_app','appIcons_DockLocationAppIcon':'dock_location',
          '[MetaWindowGroup]':'window_group'}


def audit(v):
    build=sha(base/f'build/variants/prism-{v}/checksums.json')
    rows=[]
    stages=[]
    for path in sorted(evidence.glob('prism-display-*/environment.json')):
        env=read(path)
        root=path.parent
        if env['build_manifest'] not in (initial,build) or env['case']!='display':continue
        if not (root/'run.json').exists() or not read(root/'run.json')['passed']:continue
        trace=read(root/'outputs.json')
        record={r['name']:r for r in trace['steps']}
        skipped={r['name']:r['reason'] for r in trace['skipped']}
        assert 'start' in record and all('Meta-' in a[0][0] for a in trace['physical'])
        counts=defaultdict(Counter)
        name='start'
        for line in (root/'shell.log').read_text(errors='replace').splitlines():
            marker=re.search(r'DWN-APPLY (\w+)',line)
            if marker:name=marker[1]
            if 'needs an allocation' not in line:continue
            group=next((val for key,val in families.items() if key in line),'other')
            counts[name][group]+=1
        total=sum(counts.values(),Counter())
        summary=dict(run=root.name,manifest=env['build_manifest'][:10],screen=env['monitor'],
                     second=env['second'],shell=env['gnome'],stock=env['stock'],ubuntu_dock=not env['no_dock'],
                     initial_view='overview' if env['stock'] and not env['dense'] else 'desktop',
                     checks=len(read(root/'run.json')['checks']),steps=len(record),skipped=' '.join(skipped),
                     warnings=sum(total.values()),**{k:total[k] for k in [*families.values(),'other']},
                     log_sha=sha(root/'shell.log'))
        rows.append(summary)
        for step in dict.fromkeys(['start','scale100','scale125','scale150','scale175','scale200',
                                   'rotate','mixed','reconnect','original',*record,*counts]):
            if step not in record and step not in skipped and step not in counts:continue
            r=record.get(step,{})
            stamps=counts[step]
            stages.append(dict(run=root.name,step=step,status='PASS' if r else 'NOT_RUN',
                reason=skipped.get(step,''),geometry=' + '.join(f'{q[0]},{q[1]} @{q[2]:.4g} transform {q[3]}'
                    for q in r.get('displays',[])),clashes=len(r['clashes']) if 'clashes' in r else None,
                **{k:stamps[k] for k in [*families.values(),'other']}))
        print(root.name,len(record),list(skipped),dict(total))
    if rows:export(out/'displays.csv',rows)
    if stages:export(out/'display-stages.csv',stages)


def pixel_checks(v):
    build=sha(base/f'build/variants/prism-{v}/checksums.json')
    checks=[]
    totals=[]
    for scale in (100,125,150,175,200):
        folder=evidence/f'prism-precision-{v}-{scale}'
        env=read(folder/'environment.json')
        assert read(folder/'run.json')['passed'] and env['build_manifest']==build
        d=read(folder/'precision-report.json')
        assert d['scale']==scale/100
        modes={r['name']:r['modes'] for r in read(folder/'fidelity.json')['frames']}
        assert len(modes)==8 and set(modes)==set(d['samples'])
        for name,items in d['samples'].items():
            assert len(items)==7
            for (key,pair),redirect in zip(items.items(),modes[name],strict=True):
                original,control,restore=[pair[stage] for stage in ('direct','repeated','restored')]
                assert original['pixels']==control['pixels']==restore['pixels']
                checks.append(dict(run=folder.name,manifest=build[:10],scale=scale,
                   screen=env['monitor'],condition=name,widget=key,redirect=redirect,
                   pixels=original['pixels'],changed=original['changed'],peak=original['peak'],
                   repeated=control['changed'],direct_vs_restored=restore['changed']))
        totals.append(dict(run=folder.name,manifest=build[:10],scale=scale,screen=env['monitor'],
                 **d['production'],repeat_differences=d['control']['changed'],
                 direct_restored_differences=d['restored']['changed']))
    export(out/'precision.csv',totals)
    export(out/'precision-regions.csv',checks)
    print(len(checks),'widget regions',sum(r['pixels'] for r in checks),
          'pixels',sum(r['changed'] for r in checks),'changed')


if __name__=='__main__':
    audit(sys.argv[1])
    if '--precision' in sys.argv:pixel_checks(sys.argv[1])
