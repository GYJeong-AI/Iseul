#!/usr/bin/env python3
"""Identify changes within the first real allocation and verify the moved card."""
import re
import sys

from PIL import Image, ImageChops, ImageStat
from compare_release import export
from prism_audit import base, evidence, out, read, sha, initial


def compare(a,b,rect=None):
    parts=[]
    for f in (a,b):
        with Image.open(f) as image:
            if rect:
                x,y,w,h=rect
                assert 0<=x and 0<=y and x+w<=image.width and y+h<=image.height
                image=image.crop((x,y,x+w,y+h))
            parts.append(image.convert('RGB'))
    assert parts[0].size == parts[1].size
    delta=ImageChops.difference(*parts)
    r,g,b=delta.split()
    count=delta.width*delta.height
    peak=max(high for _,high in delta.getextrema())
    return dict(pixels=count,changed=count-ImageChops.lighter(r,ImageChops.lighter(g,b)).histogram()[0],
                peak=peak,mean=round(sum(ImageStat.Stat(delta).mean)/3,4))


def signal_records(d):
    markers=read(d/'window-group.json')
    faults={}
    tag='start'
    for line in (d/'shell.log').read_text().splitlines():
        hit=re.search('DWN-APPLY (.+)$',line)
        if hit:
            tag=hit[1]
        if '[MetaWindowGroup]' in line and 'needs an allocation' in line:
            faults[tag]=faults.get(tag,0)+1
    stamp=read(d/'environment.json')
    for part in read(d/'outputs.json')['steps'][1:]:
        step=part['name']
        log=[p for p in markers['points'] if p['stage']==step]
        frame=next((p for p in log if p['kind']=='before-paint'),None)
        triggers=[p for p in log if p['kind']=='group queue-relayout' and '_rebuild' in p['frames']]
        yield dict(run=d.name,manifest=stamp['build_manifest'][:10],step=step,
                   stock=stamp['stock'],ubuntu_dock=not stamp['no_dock'],
                   experiment=markers['mode'],window_group_warnings=faults.get(step,0),
                   rebuild_to_parent=len(triggers),
                   during_allocation=sum('vfunc_allocate' in p['frames'] for p in triggers),
                   valid_at_first_paint=frame['group'] if frame else None,
                   log_sha=sha(d/'shell.log'))


def compare_builds(v,old):
    old_files=read(base/f'build/variants/prism-{old}/checksums.json')
    new_files=read(base/f'build/variants/prism-{v}/checksums.json')
    assert old_files.keys()==new_files.keys()
    assert sorted(k for k in old_files if old_files[k]!=new_files[k])==[
        'platform/core/glassSurface.js','platform/core/wallpaperView.js','shell/board.js']
    geometry=[]
    for display in ['probe-trace','wide']:
        a,b=[evidence/f'prism-display-{tag}-{display}' for tag in (old,v)]
        for d,t in ((a,old),(b,v)):
            assert read(d/'environment.json')['build_manifest']==sha(base/f'build/variants/prism-{t}/checksums.json')
            assert read(d/'run.json')['passed']
        for before,after in zip(read(a/'outputs.json')['steps'],read(b/'outputs.json')['steps'],strict=True):
            assert before['name']==after['name'] and before['widgets']['todo']==after['widgets']['todo']
            # The first set of screenshots records the primary, not the whole
            # virtual stage. Never infer a secondary image from those pixels.
            if len(before['monitors'])!=1:
                continue
            step=before['name']
            radius=before['displays'][0][2]
            roi=[round(x*radius) for x in before['widgets']['todo']]
            filename='display-'+step+'.png'
            result=compare(a/filename,b/filename,roi)
            geometry.append(dict(before=a.name,after=b.name,step=step,scale=radius,
                                 logical_box=' '.join(map(str,before['widgets']['todo'])),**result))
    export(out/'reanchor-pixels.csv',geometry)
    print(len(geometry),'mono crops',sum(r['pixels'] for r in geometry),'pixels',sum(r['changed'] for r in geometry),'changed')
    assert not any(r['changed'] for r in geometry)


def report(v,old):
    target=sha(base/f'build/variants/prism-{v}/checksums.json')
    prior=sha(base/f'build/variants/prism-{old}/checksums.json')
    manifests={initial,prior,target}
    for stage in ['iv','iw']:
        stamp=base/f'build/variants/prism-{stage}/checksums.json'
        if stamp.is_file():manifests.add(sha(stamp))
    records=[]
    pairs=[]
    for d in sorted(evidence.glob('prism-display-*')):
        if not (d/'window-group.json').exists() or not (d/'run.json').exists(): continue
        env=read(d/'environment.json')
        if env['build_manifest'] not in manifests:continue
        if not read(d/'run.json')['passed']:continue
        timeline=list(signal_records(d))
        records.extend(timeline)
        if env['rounds']:
            assert {p['step'] for p in timeline} >= {s+str(i) for s in ('detach','restore')
                                                     for i in range(1,env['rounds']+1)},d
        short=[p for p in timeline if p['step']=='scale100' or p['step'].startswith(('detach','restore'))]
        print(d.name,len(short),'transitions',sum(p['window_group_warnings'] for p in timeline),'warning',
              sum(p['during_allocation'] for p in timeline),'late',sum(p['valid_at_first_paint'] is True for p in short),'valid')
        if env['rounds']:
            for i in range(1,env['rounds']+1):
                for state,match in [('detach','scale100'),('restore','start')]:
                    step=state+str(i)
                    metrics=compare(d/('card-'+match+'.png'),d/('card-'+step+'.png'))
                    pairs.append(dict(run=d.name,manifest=env['build_manifest'][:10],
                                      stage=step,reference=match,**metrics))
    export(out/'reanchor-timing.csv',records)
    if pairs:
        export(out/'reanchor-cycles.csv',pairs)
        print('repeat captures',len(pairs),'changed',sum(p['changed'] for p in pairs))
        assert not any(p['changed'] for p in pairs if p['manifest']==target[:10])
    confirmed=[r for r in records if r['manifest']==target[:10] and not r['stock'] and
               (r['step']=='scale100' or r['step'].startswith(('detach','restore')))]
    for postfix in ('replug','replug-dock'):
        name=f'prism-display-{v}-{postfix}'
        steps=[row['step'] for row in confirmed if row['run']==name]
        assert steps==['scale100']+[f'{s}{i}' for i in range(1,7) for s in ('detach','restore')],name
    assert confirmed and all(r['valid_at_first_paint'] for r in confirmed)
    assert not any(r['during_allocation'] or r['window_group_warnings'] for r in records
                   if r['manifest']==target[:10] and not r['stock'])


if __name__=='__main__':
    compare_builds(sys.argv[1],sys.argv[2])
    report(sys.argv[1],sys.argv[2])
