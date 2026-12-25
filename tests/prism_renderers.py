#!/usr/bin/env python3
"""Two rendering backends and the GDK damage prototype in isolated sessions."""
import argparse
import statistics
from pathlib import Path
from prism_pointer import session, out, base, number, export, sha


def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('variants',nargs='+',help='each tag or tag=checksums_sha256')
    ap.add_argument('--scale',type=int,default=125)
    ap.add_argument('--destination',type=Path,default=out)
    opts=ap.parse_args()
    detail=[]
    summary=[]
    common=None
    for tag in opts.variants:
        variant,_,digest=tag.partition('=')
        digest=digest or sha(base/f'build/variants/prism-{variant}/checksums.json')
        for serial,(driver,take) in enumerate([('vulkan',1),('gl',1),('gl',2),('vulkan',2)],1):
            folder=f'prism-studio-pointer-{variant}-{opts.scale}-probe-{driver}{take}'
            cfg,rows,frames,events=session(folder,digest,opts.scale)
            assert cfg.pop('gsk')==driver
            renderer=cfg.pop('renderer')
            assert renderer.lower().startswith(driver) and len(rows)==5
            if common is None:common=cfg
            assert cfg==common,(folder,cfg,common)
            detail.extend(rows)
            report=dict(session=folder,manifest=digest,tag=variant,order=serial,renderer=renderer,
                        scale=opts.scale,gestures=len(rows),changes=sum(r['value_changes'] for r in rows),
                        previews=sum(r['preview_updates'] for r in rows),tail_max_ms=max(r['tail_ms'] for r in rows))
            for key in ['p50_ms','p95_ms','p99_ms','preview_median_ms','preview_p95_ms',
                        'gdk_present_median_ms','gdk_present_p95_ms','cost_p95_ms','changed_to_paint_p95_ms']:
                report['median_'+key]=number(statistics.median(r[key] for r in rows))
            summary.append(report)
            print(folder,renderer,report['median_preview_median_ms'],report['median_gdk_present_median_ms'],
                  report['median_cost_p95_ms'],report['median_p95_ms'])
    export(opts.destination/'renderers.csv',summary)
    export(opts.destination/'renderer-inputs.csv',detail)


if __name__=='__main__':main()
