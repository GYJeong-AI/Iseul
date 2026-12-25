#!/usr/bin/env python3
"""Supporting measurements. Keep instrumented trials separate from unmodified benchmarks."""
from pathlib import Path
from analyze_perf import analyze, load
from compare_release import export,pct,number
import sys,hashlib

base=Path(__file__).resolve().parents[1]
out=base/'docs/prism/bench'
evidence=base/'evidence'

def source(d,case):
    env=load(d,'environment')
    assert load(d,'run')['passed'] and env['case']==case and not env['record'] and env['native_gl'],d
    assert load(d,'refresh')['modes'][0]['hz']==120 and env['monitor'].endswith('@120')
    return env

def dash(v):
    # Include the independently run stock probes. Their extension was never
    # enabled, even though a launcher was registered in the private account.
    probes=sorted(evidence.glob('prism-deployment-im*'))+[evidence/('prism-deployment-'+v+'-native')]
    rows=[]
    for p in dict.fromkeys(probes):
        env=load(p,'environment')
        assert env['case']=='deployment' and load(p,'run')['passed'],p
        log=(p/'shell.log').read_text(errors='replace')
        n=log.count('firstIcon.icon is null')
        fav='org.gnome.Calculator' if env['stock'] and not env['detail'] else 'io.github.desktopwidgets.Next'
        rows.append(dict(session=p.name,shell=env['gnome'],manifest=env['build_manifest'],app=fav,
                       extension_enabled=not env['stock'],ubuntu_dock=not env['no_dock'],
                       test='append' if env['names'] else 'first',firstIcon_errors=n,
                       shell_location='dash.js:602' if '_adjustIconSize@resource:///org/gnome/shell/ui/dash.js:602' in log else '',
                       log_sha256=hashlib.sha256((p/'shell.log').read_bytes()).hexdigest()))
    assert any(not x['extension_enabled'] and x['firstIcon_errors'] for x in rows)
    assert rows[-1]['test']=='append' and not rows[-1]['firstIcon_errors']
    export(out.parent/'checks/dash-control.csv',rows)
    print(len(rows),'dash probes, including',sum(not r['extension_enabled'] for r in rows),'stock')

def main(v):
    dash(v)
    manifest=hashlib.sha256((base/('build/variants/prism-'+v)/'checksums.json').read_bytes()).hexdigest()
    conditions={}
    data=[]
    runs=[('separate','ik'),('once','il'),('batch','im')]
    if v!='im' and (evidence/('prism-popup-cost-'+v+'-120')/'run.json').is_file():
        runs.append(('release',v))
    for probe,variant in runs:
        p=evidence/('prism-popup-cost-'+variant+'-120')
        env=source(p,'popup_cost')
        if probe=='release':assert env['build_manifest']==manifest
        counter=analyze(p)
        for k in ['wall','monitor','scheme','text_scale','scale','dense','detail','names','display_scale','blur','stock','gnome','counters']:
            assert env[k]==conditions.setdefault(k,env[k]),k
        for name in ('quick','date'):
            src=load(p,'render-cost')[name]
            stats=counter['scenarios'][name]
            t=src['position']
            data.append(dict(variant=probe,session=p.name,manifest=env['build_manifest'],scene=name,
                calls=len(t),position_ms=number(sum(t)/1000),median_call_us=pct(t,.5),p95_call_us=pct(t,.95),
                paints=src['paints'],measured_frames=src['frames'],max_offset_px=src['greatest'],
                opacity_delta=src['opa'],cpu=stats['cpu'],pss_MiB=stats['pss']))
    export(out/'120hz/menu-cost.csv',data)
    samples=[]
    for tag,scale in [('quality',1.),('125',1.25),('200',2.)]:
        p=evidence/('prism-studio-rate-'+v+'-120-'+tag)
        env=source(p,'studio_rate')
        assert env['build_manifest']==manifest and (env['display_scale'] or env['scale'])==scale
        d=load(p,'studio-rate')
        assert not d['errors'] and d['hz']==120 and len(d['pixels'])==6
        for obs in d['pixels']:
            assert obs['warning'] and obs['maximum']<=4 and obs['mean']<.07
            samples.append(dict(session=p.name,monitor=env['monitor'],scale=scale,renderer=d['renderer'],
                key=obs['key'],value=obs['value'],max_channel_delta=obs['maximum'],max_channel_mean=obs['mean'],
                same_warning=obs['warning'],layer_bytes=obs['bytes']))
    export(out/'120hz/layers.csv',samples)
    print(len(data),'instrumented stages',len(samples),'preview comparisons')
    lens=evidence/('prism-lens-cost-'+v+'-120-bound')
    if (lens/'run.json').is_file():
        env=source(lens,'lens_cost')
        assert env['variant']=='prism-'+v+'-timed' and env['build_manifest']!=manifest
        rows=[]
        for name,row in load(lens,'probe').items():
            stage,turn=name.rsplit('-',1)
            enabled=int(turn) in (0,3)
            assert len(row['us'])==row['calls'],name
            assert (row['calls']>100 if enabled else row['calls']==0),name
            rows.append(dict(session=lens.name,manifest=env['build_manifest'],stage=stage,turn=int(turn),
                             lens=enabled,calls=row['calls'],paints=row['paint'],cpu=number(row['cpu']),
                             elapsed_per_core_percent=number(row['directCPU']) if enabled else None,
                             elapsed_ms=number(sum(row['us'])/1000) if enabled else None,
                             median_us=pct(row['us'],.5),p95_us=pct(row['us'],.95)))
        assert len(rows)==8
        export(out/'120hz/lens-cost.csv',rows)
    trial=evidence/('prism-banner-cost-'+v+'-abccba')
    if (trial/'run.json').is_file():
        assert load(trial,'run')['passed'] and load(trial,'environment')['build_manifest']==manifest
        from analyze_banner_cost import analyze as analyze_filter
        analyze_filter(trial)
        proof=load(trial,'filter-cost')
        assert [r['test'].split('-')[0] for r in proof['runs']]==['original','full','bypass','bypass','full','original']
        (out/'filter').mkdir(exist_ok=True)
        (out/'filter/filter-cost.json').write_bytes((trial/'filter-cost.json').read_bytes())
if __name__=='__main__':main(sys.argv[1])
