#!/usr/bin/python3
"""Compare measured clock glyphs at matching output scales and font sizes."""
from prism_audit import base, out, evidence, initial, read, sha
from compare_release import export
from statistics import median
import sys

def main(v):
    manifest=sha(base/f'build/variants/prism-{v}/checksums.json')
    rows=[]
    for scale in (100,125,150,175,200):
        a=evidence/('prism-clock-v1-'+('serial' if scale==100 else str(scale)+'-matched'))
        b=evidence/('prism-clock-'+v+('' if scale==100 else '-'+str(scale)))
        configs=[]
        for folder,current in ((a,initial),(b,manifest)):
            env=read(folder/'environment.json')
            assert env['build_manifest']==current and read(folder/'run.json')['passed']
            assert not env['stock'] and not env['record']
            configs.append(tuple(env[k] for k in ('monitor','gnome','wall','native_gl','text_scale','scale','display_scale','scheme','detail')))
        assert configs[0]==configs[1],(scale,configs)
        before,after=[read(folder/'clock-report.json') for folder in (a,b)]
        samples=[]
        for old,new in zip(before,after,strict=True):
            assert all(old[k]==new[k] for k in ('text','size','height','font','id'))
            r=dict(scale_pct=scale,text_scale=env['text_scale'],id=old['id'],font=old['font'],size=old['size'],
                   before_run=a.name,after_run=b.name,before_manifest=initial[:10],after_manifest=manifest[:10])
            for name,source in [('before',old),('after',new)]:
                for field in ['top','bottom','errorY','clipped']:
                    r[name+'_'+field]=source[field]
            rows.append(r)
            samples.append(r)
        def stats(tag):
            vals=[abs(r[tag+'_errorY']) for r in samples]
            return tuple(round(f(vals),3) for f in (median,max))
        print(scale,len(samples),stats('before'),stats('after'),samples[0]['before_errorY'],samples[0]['after_errorY'])
    assert len(rows)==50 and not any(r['after_clipped'] for r in rows)
    export(out/'clock-pairs.csv',rows)

if __name__=='__main__':main(sys.argv[1])
