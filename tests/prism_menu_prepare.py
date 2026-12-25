#!/usr/bin/env python3
"""A/B control only. Build and dismiss a hidden glass actor after pointer entry."""
from statistics import median
import sys
from prism_audit import evidence,base,read,sha
from compare_release import export,number
from prism_rate import out


def main(v):
    target=sha(base/f'build/variants/prism-{v}/checksums.json')
    rows=[]
    prior=0
    settings={}
    for n,arm in enumerate(('control','prepare','prepare','control','prepare','control','control','prepare'),1):
        root=evidence/f'prism-first-menu-{v}-120-{arm}-{n}'
        cfg=read(root/'environment.json')
        assert cfg['monitor']=='1440x900@120' and cfg['counters'] and cfg['native_gl'] and cfg['detail']
        assert not cfg['stock'] and not cfg['record'] and cfg['case']=='first_menu'
        assert cfg['build_manifest']==target and read(root/'run.json')['passed']
        for k in ('scheme','wall','gnome','scale','display_scale','blur','text_scale','no_dock','minimal_services'):
            assert settings.setdefault(k,cfg[k])==cfg[k]
        sample=read(root/'preparation.json')
        assert cfg['dense']==sample['prepare']==(arm=='prepare')==(sample['preparationMs']>0)
        assert sample['hz']==120 and len(sample['open'])==3
        for index,m in enumerate(sample['open'],1):
            assert prior<m['t']<=m['dispatch']<=m['enter']<=m['returned']<=m['visible']<=m['content']
            prior=m['content']
            assert 0<=m['positionMs']<=m['returned']-m['enter']+.002
            rows.append(dict(run=root.name,manifest=target[:10],mode=arm,order=n,index=index,
                prepare_ms=number(sample['preparationMs']) if index==1 else None,
                input_to_handler_ms=number(m['enter']-m['t']),handler_ms=number(m['returned']-m['enter']),
                position_ms=number(m['positionMs']),outer_ms=number(m['visible']-m['t']),
                content_ms=number(m['content']-m['t'])))
    export(out/'menu-preparation.csv',rows)
    for arm in ('control','prepare'):
        for n in range(1,4):
            a=[r for r in rows if r['mode']==arm and r['index']==n]
            print(arm,n,{k:number(median(r[k] for r in a)) for k in a[0] if k.endswith('_ms') and a[0][k] is not None})


if __name__=='__main__':main(sys.argv[1])
