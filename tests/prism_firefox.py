"""Group real, decoded Firefox corner samples, keeping the reproducer separate."""
import sys
from compare_release import export, number, pct
from prism_audit import base, evidence, out, sha
from prism_visual import load, pic
from PIL import ImageChops, ImageStat
from measure_firefox import measure


def compare_route(folder, target, regions):
    """Temporal motion within a sample and residual changes across A-B-B-A
    are different observations. Native GL can exhibit only the second."""
    result=[]
    plan=['a-client','b-root','c-root','d-client']
    assert len({tuple(regions[k]['region']) for k in plan})==1
    frames={name:pic(folder,load(folder,name+'-trace')['rows'][0]['file']) for name in plan}
    for a,b in [*zip(plan,plan[1:]),(plan[0],plan[-1])]:
        diff=ImageChops.difference(frames[a],frames[b])
        r,g,blue=diff.split()
        absolute=ImageChops.lighter(r,ImageChops.lighter(g,blue))
        counts=absolute.histogram()
        row=dict(run=folder.name,manifest=target[:10],first=a,second=b,width=diff.width,
                 height=diff.height,mean_rgb_change=number(sum(ImageStat.Stat(diff).mean)/3),
                 changed_pixels=sum(counts[1:]),above_8=sum(counts[9:]),peak=absolute.getextrema()[1],
                 within_first=regions[a]['changeEvents'],within_second=regions[b]['changeEvents'])
        result.append(row)
    assert not result[-1]['changed_pixels'],(folder,'failed to restore original client view',result[-1])
    return result


def theme_recovery(v):
    """Compare only the identical browser chrome, excluding web page content."""
    target=sha(base/f'build/variants/prism-{v}/checksums.json')
    details=[]
    for suffix in ['d13','d13-120-click','mixed-click']:
        p=evidence/f'prism-firefox-theme-{v}-{suffix}'
        env=load(p,'environment')
        assert load(p,'run')['passed'] and env['build_manifest']==target
        assert env['blur'] and env['case']=='firefox_theme'
        views=load(p,'firefox-views')
        assert [q['mode'] for q in views]==['original','opaque','alpha','glass','remove']
        assert len({tuple(q['bounds']) for q in views})==1
        x,y,w,h=views[0]['bounds']
        assert (x,y,w)==(183,91,1072) and h>84
        samples={q['mode']:pic(p,q['mode']).crop((x,y,x+w,y+84)) for q in views}
        for a,b in [('original','opaque'),('opaque','alpha'),('alpha','glass'),('original','remove')]:
            delta=ImageChops.difference(samples[a],samples[b])
            r,g,blue=delta.split()
            counts=ImageChops.lighter(r,ImageChops.lighter(g,blue)).histogram()
            details.append(dict(run=p.name,manifest=target[:10],gnome=env['gnome'],first=a,second=b,
                                x=x,y=y,width=w,height=84,changed_pixels=sum(counts[1:]),
                                above8=sum(counts[9:]),mean_srgb=number(sum(ImageStat.Stat(delta).mean)/3),
                                maximum=max(i for i,v in enumerate(counts) if v)))
            if (a,b)==('alpha','glass'):assert sum(counts[9:])>0
        print(p.name,'alpha change',details[-3]['mean_srgb'],'glass',details[-2]['mean_srgb'],
              'recovery residual',details[-1]['changed_pixels'])
    export(out/'firefox-modes.csv', details)


def inspect(v, targets):
    target = sha(base / 'build/variants' / ('prism-' + v) / 'checksums.json')
    rows, motions, changes = [], [], []
    for suffix in targets:
        folder = evidence / f'prism-firefox-{v}-{suffix}'
        env = load(folder, 'environment')
        assert load(folder, 'run')['passed'] and env['build_manifest'] == target
        assert env['case'] == 'firefox' and env['detail'] and env['blur']
        assert not env['record'] and not env['stock'] and not env['x11']
        mixed = bool(env.get('browser_rootfs'))
        if mixed:
            assert env['native_gl'] and not env['rootfs']
            hz=load(folder, 'refresh')['modes'][0]['hz']
            assert abs(hz - 120)<.5
            sweep=load(folder, 'browser-sweep')
            assert all(count and client and blur for t, x, count, client, blur in sweep)
            gaps=[b[0]-a[0] for a, b in zip(sweep,sweep[1:])]
            for k, (ms,x,count,client,blur) in enumerate(sweep):
                motions.append(dict(run=folder.name, paint=k+1, ms=number(ms), x=number(x),
                                    delta_ms=number(gaps[k-1]) if k else None,
                                    clones=count,foreground_only=client,blur_mapped=blur))
            print('moving', len(sweep), 'paints, p95',pct(gaps,.95))
        else:
            assert env['rootfs'] and env['libgl_always_software']=='1'
            hz = int((env['monitor']+'@60').split('@')[1])
        measure(folder)
        sampled = load(folder,'corners')
        changes.extend(compare_route(folder,target,sampled))
        labels = {r['tag']:r for r in load(folder,'firefox')['states']}
        detached=labels.pop('detached')
        assert not detached['originalBlur'] and all(c[2]==255 for c in detached['children'])
        assert set(labels)==set(sampled)
        assert {'plain','osd-static','osd-live','banner-live','banner-static',
                'a-client','b-root','c-root','d-client','under-panel','landed'} <= set(sampled)
        for scene, hit in sampled.items():
            flag=scene in ('b-root','c-root')
            source=labels[scene]
            assert hit['samples'] >= 8 and hit['region'][2:]==[314,192]
            rows.append(dict(run=folder.name,manifest=target[:10],shell=env['gnome'],
                             shell_renderer='native' if mixed else 'software',
                             browser_renderer='software',hz=hz,theme='Aurora Glass' if env['names'] else 'default',
                             test='forced root' if flag else 'ordinary',scenario=scene,
                             source=source['drawable'],blur=source['originalBlur'],
                             samples=hit['samples'],changes=hit['changeEvents'],distinct=hit['distinct'],
                             max_channel_delta=hit['maxPeak'],max_changed_px=hit['maxPixels'],
                             duration_ms=number(hit['spanMs']),sample_median_ms=number(hit['medianSamplingMs']),
                             max_gap_ms=number(hit['maxGapMs']),stage_paint_signals=hit['stagePaintSignals']))
        for label in ('ordinary','forced root'):
            group=[r for r in rows if r['run']==folder.name and r['test']==label]
            print(folder.name, label, sum(r['samples'] for r in group),
                  sum(r['changes'] for r in group),max(r['max_gap_ms'] for r in group))
    export(out/'firefox-corners.csv', rows)
    export(out/'firefox-route.csv', changes)
    if motions:
        export(out/'firefox-movement.csv', motions)
    assert not [r for r in rows if r['test']=='ordinary' and r['changes']], 'Inspect changing production corners'


if __name__ == '__main__':
    if len(sys.argv)==2:theme_recovery(sys.argv[1])
    inspect(sys.argv[1], sys.argv[2:] or ('d13','d13-aurora','mixed','mixed-aurora'))

