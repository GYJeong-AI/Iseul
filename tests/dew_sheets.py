#!/usr/bin/python3
"""Extract lossless native-size crops from the original private GNOME casts.

These are observation sheets. Do not resample, synchronize by appearance,
interpolate frames, or replace unavailable samples. Verify the placed bytes.
"""
import argparse
import csv
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import tempfile
from PIL import Image
from dew_compare import read

STEPS=[('hover-maximize','Hover maximize',240),('press-maximize','Button down',115),
       ('osd','Volume overlay',600),('banner','Notification',710),
       ('move','Move',890),('resize','Resize',620),
       ('metrics-hold','Panel overlap',1430),('second-window','Window behind',754)]


def choose(path):
    assert read(path/'run.json')['passed']
    env=read(path/'environment.json')
    trace=read(path/'dew.json')
    assert env['monitor']=='1440x900@120' and env['record'] and trace['renderNode']
    with (path/'frame-analysis.csv').open() as f:records=list(csv.DictReader(f))
    assert len(records)==read(path/'frame-analysis.json')['samples']
    rows=[]
    for tag,caption,ms in STEPS:
        candidates=[r for r in records if r['action']==tag]
        if not candidates:raise ValueError('Missing '+tag)
        rows.append(min(candidates,key=lambda r:abs(float(r['sinceEventMs'])-ms)))
    return rows


def extract(folder,rows,dest):
    dest.mkdir()
    idx=[int(r['index']) for r in rows]
    assert idx==sorted(set(idx))
    clause='select='+'+'.join('eq(n\\,'+str(n)+')' for n in idx)
    command=['ffmpeg','-nostdin','-v','error','-threads','2','-i',str(folder/'stage.mkv'),'-an',
        '-filter_threads','1','-vf',clause,'-fps_mode','passthrough','-pix_fmt','rgb24','-threads','1',
        str(dest/'frame-%02d.png')]
    subprocess.run(command,check=True)
    results=[]
    for i,row in enumerate(rows,1):
        file=dest/f'frame-{i:02}.png'
        x,y=int(row['x']),int(row['y'])
        crop=f'314x192+{x}+{y}'
        with Image.open(file) as screen:
            assert screen.size==(1440,900)
            actual=screen.crop((x,y,x+314,y+192)).tobytes()
            assert sha256(actual).hexdigest()==row['sha256']
        results.append((file,crop))
    return results


def compare(before,after,dest):
    dirs=[before,after]
    sources=[read(folder/'dew.json') for folder in dirs]
    assert [s['variant'] for s in sources]==['aurora','iseul']
    assert sources[0]['binary']==sources[1]['binary']
    binary='Snap Firefox 162.0.1 binary' if 'dwn-firefox' in sources[0]['binary'] else 'Firefox ESR 153.9.0'
    rows=[choose(d) for d in dirs]
    dest.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        captures=[extract(d,row,Path(td)/str(i)) for i,(d,row) in enumerate(zip(dirs,rows))]
        cmd=['magick','-background','#101720','-fill','#f4f7fb','-gravity','West',
             '-font','DejaVu-Sans','-pointsize','16']
        def label(w,h,s):cmd.extend(['-size',f'{w}x{h}','label:  '+s,'+size'])
        label(1280,39,binary+'    /    Wayland    ·    RTX 3060    ·    1440×900 @ virtual 120 Hz    ·    Blur my Shell 78')
        cmd.extend(['-fill','#a6bfd7','-pointsize','14'])
        label(1280,30,'Native upper-right 314×192 px crops    /    Times from first hover    ·    Panel time from each event    ·    Real captured frames')
        cmd.extend(['-pointsize','16'])
        for start in range(0,len(STEPS),2):
            cmd.extend(['(','-fill','#8bd7f4'])
            for j in (start,start+1):label(640,35,STEPS[j][1])
            cmd.extend(['+append',')','(','-pointsize','14','-fill','#f4f7fb'])
            for j in (start,start+1):
                for i,side in enumerate(['Aurora','Iseul']):
                    row=rows[i][j]
                    label(320,28,f"{side}    {float(row['elapsedMs'])/1000:.3f} s   /   +{float(row['sinceEventMs']):.0f} ms    #{row['index']}")
            cmd.extend(['+append',')','('])
            for j in (start,start+1):
                for side in captures:
                    file,crop=side[j]
                    cmd.extend(['(',str(file),'-gravity','NorthWest','-crop',crop,'+repage',
                                '-gravity','West','-extent','320x192',')'])
            cmd.extend(['+append',')','-pointsize','16'])
        cmd.extend(['-append','-bordercolor','#101720','-border','18',str(dest)])
        subprocess.run(cmd,check=True)
    with Image.open(dest) as sheet:
        for side in range(2):
            for j,row in enumerate(rows[side]):
                x=18+320*(2*(j%2)+side)
                y=18+69+63+255*(j//2)
                image=sheet.crop((x,y,x+314,y+192)).convert('RGB')
                assert sha256(image.tobytes()).hexdigest()==row['sha256']
    dest.with_suffix('.json').write_text(json.dumps(dict(zip([d.name for d in dirs],rows)),indent=1)+'\n')
    print('PASS',dest,'16 verified native crops')


if __name__=='__main__':
    p=argparse.ArgumentParser()
    for name in ('before','after','dest'):p.add_argument(name,type=Path)
    args=p.parse_args()
    compare(args.before,args.after,args.dest)
