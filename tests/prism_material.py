#!/usr/bin/env python3
"""Real high-rate GTK adjustment sweeps. Separate window paints, slider
callbacks, delivered preview images and optional worker instrumentation."""
import argparse
import json
import statistics
from pathlib import Path
from compare_release import export,number,pct
from prism_audit import sha
from prism_rate import base,read,evidence,out,initial

keys=('glass-refraction','glass-blur','glass-tint','transparency','glass-radius')


def gaps(items):
    return [b-a for a,b in zip(items,items[1:])]


def inspect(folder,manifest,launch,version,scale):
    assert read(folder,'run')['passed'],folder
    env=read(folder,'environment')
    assert env['build_manifest']==manifest and env['case']=='studio_rate' and env['detail']
    assert env['native_gl'] and not env['rootfs'] and not env['record']
    assert not env['counters'] and not env['stock'] and env['rounds']==5
    assert (env['display_scale'] or 1)*100==scale
    assert abs(read(folder,'refresh')['modes'][0]['hz']-120)<.5
    data=read(folder,'studio-rate'+('-'+launch if launch else ''))
    assert not data['errors'] and data['hz']==120 and not (env['names'] and env['dense'])
    if version=='v1':
        assert not env['dense'] and data['tiles']['payload'] is None
    else:
        assert 0<data['tiles']['payload']<=12*1024*1024
    conditions={k:env[k] for k in ['wall','gnome','monitor','scale','display_scale','scheme','no_dock',
                                     'text_scale','names','dense','minimal_services','detail','rounds','gsk','blur','x11']}
    conditions.update(window=data['window'],renderer=data['renderer'],surface=data['tiles']['surface'])
    if env['dense']:conditions['parts']=data['tiles']['parts']
    sections=[x for x in data['stages'] if x['name'].startswith('sweep-')]
    assert tuple(s['name'][6:] for s in sections)==keys
    result=[]
    for stage in sections:
        key=stage['name'][6:]
        stop=stage['period']
        events=[p[0] for p in stage['paint'] if 0<=p[0]<=stop]
        updates=[t for t in stage['preview'] if 0<=t<=stop]
        action=[t[1]-t[0] for t in stage['input'] if t[0]<=stop]
        observed=[r[2] for r in data.get('calls',[]) if r[0]=='Layers.compose' and
                  stage['start']<=r[1]<stage['end'] and not r[3]]
        assert len(events)>2 and len(updates)>2 and len(action)>5 and set(updates)<=set(events), (folder,key,len(events),len(updates))
        assert not env['dense'] or observed, (folder,key)
        times=gaps(events)
        delivered=gaps(updates)
        assert min(times)>0 and min(delivered)>0
        result.append(dict(session=folder.name,manifest=manifest[:10],version=version,scale=scale,
            launch=launch or 'instrumented',key=key,period_ms=stop,inputs=len(action),handler_p95_ms=pct(action,.95),
            paints=len(events),paint_median_ms=number(statistics.median(times)),paint_p95_ms=pct(times,.95),paint_p99_ms=pct(times,.99),
            paint_max_ms=number(max(times)),paints_over_12_5=sum(t>12.5 for t in times),
            preview_updates=len(updates),preview_median_ms=number(statistics.median(delivered)),
            preview_p95_ms=pct(delivered,.95),preview_p99_ms=pct(delivered,.99),preview_max_ms=number(max(delivered)),
            worker_median_ms=number(statistics.median(observed)) if observed else None,
            worker_p95_ms=pct(observed,.95),payload=data['tiles']['payload'],
            cache_bytes=sum(data['tiles']['workspaces']) if data['tiles']['workspaces'] is not None else None))
    return conditions,result


def render_quality(folder,manifest,scale,hover):
    """Exact native-size readback of both paths after the measured portion."""
    from PIL import Image,ImageChops,ImageStat
    record=read(folder,'studio-rate')
    stats=record['textureComparison']
    for key,(outer,actual) in record['hoverBounds'].items():
        for lo,base,hi,limit in zip(actual[:2],outer[:2],actual[2:],outer[2:]):
            assert base<=lo<hi<=limit
        hover.append(dict(session=folder.name,manifest=manifest[:10],scale=scale,key=key,
                       allowed=' '.join(map(str,outer)),changed=' '.join(map(str,actual))))
    assert len(record['hoverBounds'])>=4
    images=[]
    for name in ['texture','cairo']:
        with Image.open(folder/('render-'+name+'.png')) as image:
            assert list(image.size)==stats['size']
            images.append(image.convert('RGBA'))
    w,h=images[0].size
    dx=18*((scale+99)//100)
    diff=ImageChops.difference(*images)
    inside=[diff.crop(box) for box in ((dx,0,w-dx,h),(0,dx,w,h-dx))]
    max_inside=max(hi for part in inside for _,hi in part.getextrema())
    assert stats['innerMax']==max_inside<=2 and stats['innerMean']<=.05
    for backdrop in ['#0C1421','#F9FCFF']:
        bg=Image.new('RGBA',(w,h),backdrop)
        over=ImageChops.difference(*(Image.alpha_composite(bg,pic) for pic in images)).convert('RGB')
        hist=over.convert('L').histogram()
        yield dict(session=folder.name,manifest=manifest[:10],scale=scale,background=backdrop,
                   width=w,height=h,inner_max=max_inside,alpha_max=diff.getextrema()[3][1],
                   visible_max=max(hi for _,hi in over.getextrema()),
                   luma_changed=sum(hist[1:]),luma_8plus=sum(hist[8:]),
                   mean_rgb=round(statistics.mean(ImageStat.Stat(over).mean),6))


def main():
    args=argparse.ArgumentParser()
    args.add_argument('current')
    args.add_argument('--base',default='ip')
    args.add_argument('--measure',action='store_true')
    args.add_argument('--suffix')
    args.add_argument('--baseline-suffix',default='',help='Use another dated baseline series, preserving the previous A-B-B-A records')
    args.add_argument('--scale',nargs='+',type=int,default=[100,125,200])
    args.add_argument('--destination',type=Path,default=out)
    cfg=args.parse_args()
    suffixes=([cfg.suffix] if cfg.suffix else (['-measure'] if cfg.measure else ['-take1','-take2']))
    tags=[cfg.base,cfg.current]
    manifests={k:initial if k=='v1' else sha(base/f'build/variants/prism-{k}/checksums.json') for k in tags}
    rows=[]
    summary=[]
    renders=[]
    hover=[]
    for scale in cfg.scale:
        conditions={}
        env_order=[]
        for suffix in suffixes:
            for tag in tags:
                stamp=cfg.baseline_suffix if tag==cfg.base else ''
                folder=evidence/f'prism-studio-rate-{tag}-material-{scale}{suffix}{stamp}'
                env_order.append(((folder/'environment.json').stat().st_mtime,tag))
                if cfg.measure and tag==cfg.current:
                    renders.extend(render_quality(folder,manifests[tag],scale,hover))
                for launch in [''] if cfg.measure else ['initial','reopen']:
                    control,group=inspect(folder,manifests[tag],launch,tag,scale)
                    assert conditions.setdefault(launch,control)==control, (folder,launch)
                    rows.extend(group)
        if not cfg.measure and not cfg.suffix:
            assert [item[1] for item in sorted(env_order)]==tags+tags[::-1]
        for key in keys:
            for tag in tags:
                group=[row for row in rows if row['scale']==scale and row['key']==key and row['version']==tag]
                med=lambda k:number(statistics.median(r[k] for r in group)) if all(r[k] is not None for r in group) else None
                summary.append(dict(scale=scale,key=key,stage=tag,manifest=manifests[tag][:10],samples=len(group),
                    paint_max_ms=max(r['paint_max_ms'] for r in group),
                    preview_max_ms=max(r['preview_max_ms'] for r in group),
                    **{k:med(k) for k in ('paints','paint_median_ms','paint_p95_ms','paint_p99_ms','paints_over_12_5',
                    'preview_updates','preview_median_ms','preview_p95_ms','preview_p99_ms','worker_median_ms','worker_p95_ms',
                    'payload','cache_bytes')}))
                print(scale,key,tag,*(summary[-1][k] for k in ['paints','paint_median_ms','preview_updates',
                      'preview_median_ms','worker_median_ms','worker_p95_ms']))
    cfg.destination.mkdir(parents=True,exist_ok=True)
    prefix='gesture-worker' if cfg.measure else 'gestures'
    export(cfg.destination/(prefix+'.csv'),summary)
    export(cfg.destination/(prefix+'-runs.csv'),rows)
    if renders:export(cfg.destination/'gesture-render.csv',renders)
    if hover:export(cfg.destination/'gesture-hover.csv',hover)


if __name__=='__main__':
    main()
