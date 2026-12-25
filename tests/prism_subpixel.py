"""Measure isolated native BMS client tracking, with no pixel readback in the sweeps."""
import sys, statistics
from PIL import ImageChops,ImageStat
from prism_visual import load,pic,initial,evidence
from prism_audit import base,out,sha
from compare_release import export,number,pct


def inspect(v, suffix='-span'):
    target=sha(base/f'build/variants/prism-{v}/checksums.json')
    roots=[evidence/f'prism-blur-{key}-motion{suffix}' for key in ('v1',v)]
    frames=[]; held=[]; summary=[]; settings=[]
    for folder,manifest in zip(roots,(initial,target)):
        env=load(folder,'environment')
        assert env['build_manifest']==manifest and load(folder,'run')['passed'], folder
        assert env['native_gl'] and env['blur'] and env['detail'] and not env['record']
        settings.append({k:env[k] for k in ['wall','gnome','monitor','scale','scheme','no_dock','text_scale']})
        data=load(folder,'subpixel')
        assert abs(data['rate']-120)<.5 and data['reference']==(manifest==initial)
        assert len(data['rows'])==10 and len(data['sweeps'])==2 and len(data['guards'])==8
        assert all(g['rejected'] and g['blur'] for g in data['guards'])
        def record(e,phase,mode,k,dt=None):
            panel,banner,osd=e['flags']
            assert e['client'] and e['live'] and all(e['mapped'])
            if manifest==target:assert panel and banner and osd and e['delta']<.01
            return dict(run=folder.name,mode=mode,phase=phase,index=k,x=e['x'],y=e['y'],
                        panel=panel,banner=banner,osd=osd,client_only=e['client'],blur_live=e['live'],
                        copies=e['count'],max_xy_error_px=number(e['delta']) if e['count'] else None,
                        time_ms=e.get('ms'),dt_ms=number(dt) if dt is not None else None)
        for sweep in data['sweeps']:
            mode=sweep['mode']; rows=sweep['list']
            samples=[r for r in data['rows'] if r['tag'].startswith(mode+'-')]
            assert [r['dx'] for r in samples]==[0,.25,.5,.75,1]
            assert all(abs(r['x']-samples[0]['x']-r['dx'])<.001 for r in samples)
            # Right-side status icons are static, with no clock or resource meters.
            # Compare adjacent samples of the same run, never different backgrounds.
            prior=None; step=[]
            for k,e in enumerate(samples):
                assert e['tag']==mode+'-'+str(k)
                img=pic(folder,e['tag'])
                x,y,w,h=e['rect']
                box=(max(x,x+w-88),max(y,0),min(x+w,img.width),min(y+h,img.height))
                panel=img.crop(box)
                assert panel.width>=80 and panel.height>12
                if prior is not None:
                    step.append(statistics.mean(ImageStat.Stat(ImageChops.difference(prior,panel)).mean))
                held.append(dict(**record(e,'held',mode,k),tag=e['tag'],dx=e['dx'],
                                 box=' '.join(map(str,box)),rgb_delta=number(step[-1]) if step else None))
                prior=panel
            gaps=[b['ms']-a['ms'] for a,b in zip(rows,rows[1:])]
            frames.extend(record(e,'sweep',mode,k,gaps[k-1] if k else None) for k,e in enumerate(rows))
            entry=dict(run=folder.name,mode=mode,paints=len(rows),panel=sum(e['flags'][0] for e in rows),
                       banner=sum(e['flags'][1] for e in rows),osd=sum(e['flags'][2] for e in rows),
                       all_three=sum(all(e['flags']) for e in rows),guards=sum(g['rejected'] for g in data['guards'] if g['mode']==mode),
                       max_held_step_rgb=number(max(step)),paint_gap_median_ms=number(statistics.median(gaps)),
                       paint_gap_p95_ms=number(pct(gaps,.95)),paint_gap_max_ms=number(max(gaps)),
                       gaps_above_1_5_periods=sum(dt>1500/data['rate'] for dt in gaps))
            summary.append(entry)
            print(entry)
    assert settings[0]==settings[1]
    for name,rows in [('subpixel',summary),('subpixel-frames',frames),('subpixel-stills',held)]:
        export(out/(name+'.csv'),rows)
    return roots

if __name__=='__main__':inspect(*sys.argv[1:])
