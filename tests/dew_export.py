#!/usr/bin/python3
"""Make timestamped VFR copies of isolated lab movies. No invented frames.

The original RGB recording is retained for analysis. The H.264 distribution
copy is not fed back into the pixel comparisons.
"""
import argparse
import csv
import itertools
import json
import re
import subprocess
from pathlib import Path

from dew_report import read


def stamps(path):
    output=subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0',
        '-show_entries','frame=best_effort_timestamp_time','-of','json',str(path)])
    return [float(x['best_effort_timestamp_time'])*1e3 for x in json.loads(output)['frames']]


def export(source,out):
    assert read(source/'run.json')['passed']
    meta=read(source/'dew.json')
    env=read(source/'environment.json')
    report=read(source/'frame-analysis.json')
    assert meta['plan']=='video' and meta['hz']==120 and env['record']
    with (source/'frame-analysis.csv').open() as file:frames=list(csv.DictReader(file))
    original=source/'stage.mkv'
    before=stamps(original)
    assert len(before)==len(frames)==report['samples']
    assert max(abs(t-float(row['ptsMs'])) for t,row in zip(before,frames))<1.1
    arm={'aurora':'Aurora   /   before','iseul':'Iseul 1.0.0   /   after'}[meta['variant']]
    program='Firefox 162.0.1 (Snap binary)' if env['snap_binary'] else 'ESR 153.9.0'
    gpu='RTX 3060' if meta.get('renderNode') else 'llvmpipe'
    caption=arm+'    '+program+'  |  '+gpu+'   ·   Wayland  1440×900  virtual 120 Hz'
    font='/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf'
    def draw(text,x,color):
        return f"drawtext=fontfile={font}:text='{text}':fontcolor={color}:fontsize=16:x={x}:y=15"
    filters=['pad=iw:ih+46:0:46:color=0x141a23',draw(caption,16,'0xf1f5fc')]
    elapsed=r"t = %{eif\:round(1000*t-"+str(report['firstInputMs'])+r")\:d} ms"
    filters.append(draw(elapsed,970,'0x84d6ff'))
    for action,items in itertools.groupby(frames,key=lambda v:v['action']):
        assert re.fullmatch('[a-z0-9-]+',action)
        seq=list(items)
        filters.append(draw(action.replace('-',' '),1155,'0x94ebc2')+
                       ":enable='between(n,"+seq[0]['index']+","+seq[-1]['index']+")'")
    out.parent.mkdir(parents=True,exist_ok=True)
    subprocess.run(['ffmpeg','-nostdin','-v','error','-n','-threads','2','-i',str(original),
                    '-map','0:v:0','-an','-vf',','.join(filters),'-filter_threads','2',
                    '-fps_mode','passthrough','-enc_time_base','1:1000','-c:v','libx264',
                    '-threads','3','-preset','fast','-crf','15','-pix_fmt','yuv420p',
                    '-movflags','+faststart',str(out)],check=True)
    after=stamps(out)
    assert len(after)==len(before)
    delta=max(abs(a-b) for a,b in zip(after,before))
    assert delta<.1,delta
    summary=dict(source=source.name,file=out.name,frames=len(after),vfr=True,maxPtsDeltaMs=delta,
                 firstInputMs=report['firstInputMs'],timeAlignmentRangeMs=report['offsetRangeMs'],
                 lastPtsMs=after[-1])
    print(json.dumps(summary))
    out.with_suffix('.json').write_text(json.dumps(summary,indent=2)+'\n')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('source',type=Path)
    parser.add_argument('out',type=Path)
    args=parser.parse_args()
    export(args.source,args.out)
