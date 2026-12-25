#!/usr/bin/env python3
"""Summarise each measured recording. Read adjacent frames from the actual video.
An intensity change is a review cue. It is not a dropped-frame measurement."""
from pathlib import Path
import json, sys, hashlib, subprocess, tempfile
from compare_release import export
from prism_gallery import note
from prism_visual import base, initial

root=base/'docs/prism'
video=root/'recordings'

def sheet(file,summary,frames,cues):
    # The viewing video already has timestamps. Copy complete scaled frames
    # intact and add larger frame indices outside each group for inspection.
    n=5
    cell=316
    width=cell*n+20
    height=255
    cmd=['magick','-size',f'{width}x{len(cues)*height+74}','xc:#111923','-gravity','NorthWest']
    side='수정 전' if summary['manifest']==initial else '수정 후'
    title=summary['title']+'   ·   '+side+'   ·   1.0.0   ·   '+summary['manifest'][:10]
    cmd+=note(title,18,10,20,'#FAFCFF',True)
    cmd+=note('GNOME Shell 50.1   ·   Wayland 격리   ·   RTX 3060   ·   1440 × 900   ·   100%   ·   가운데가 검사 표본, 좌우는 인접 프레임',18,38,15)
    ids=sorted({j for i,pulse,phase in cues for j in range(max(i-2,0),min(i+3,len(frames)))})
    sel='+'.join(f'eq(n\\,{i})' for i in ids)
    with tempfile.TemporaryDirectory() as tmp:
        subprocess.run(['ffmpeg','-v','error','-nostdin','-threads','2','-filter_threads','2','-i',
            str(video/summary['file']),'-vf',f'select={sel},scale=306:-2:flags=lanczos',
            '-fps_mode','passthrough','-enc_time_base','1:1000','-threads','1',str(Path(tmp)/'%05d.png')],check=True)
        refs=dict(zip(ids,sorted(Path(tmp).glob('*.png')),strict=True))
        for j,(index,pulse,phase) in enumerate(cues):
            top=70+j*height
            cmd+=note(phase,15,top,15,'#FAFCFF',True)
            for i in range(n):
                f=index+i-2
                if f not in refs:continue
                left=15+i*cell
                tag=f"F{f}    +{frames[f]['ptsMs']:.0f} ms"
                cmd+=note(tag,left,top+23,14,'#80CCFF' if f==index else '#BBCFDE',True)
                cmd+=[str(refs[f]),'-geometry',f'+{left}+{top+45}','-composite']
        subprocess.run(cmd+['-strip','PNG24:'+str(video/file)],check=True)

def main(v,selection):
    target=hashlib.sha256((base/('build/variants/prism-'+v)/'checksums.json').read_bytes()).hexdigest()
    rows=[]
    for rec in json.loads((video/'movies.json').read_bytes()):
        key=rec['file'].removesuffix('.mp4')
        if selection and not any(key.startswith(prefix) for prefix in selection):continue
        meta=json.loads((video/(key+'-frames.json')).read_bytes())
        s=meta['summary']
        assert rec==s and s['manifest']==(initial if key.endswith('-before') else target),key
        frames=meta['frames']
        assert len(frames)==s['exposures']
        assert all(b['ptsMs']>a['ptsMs'] for a,b in zip(frames,frames[1:]))
        interest=sorted((i,x,tag) for tag,entries in s['jumps'].items() for i,x in entries)
        path=(key+'-review.png') if interest else None
        if path:
            sheet(path,s,frames,interest)
        print(key,len(frames),s['blackMax'],len(interest))
        rows.append(dict(clip=rec['file'],session=s['run'],manifest=s['manifest'],duration_ms=s['durationMs'],
            frames=len(frames),max_time_error_ms=s['handoff_delta_max_ms'],max_black_fraction=s['blackMax'],
            full_black_frames=sum(f['black']>=.995 for f in frames),cues=len(interest),
            frame_numbers=' '.join(str(i) for i,_,_ in interest),review=path or ''))
    if not selection:export(root/'checks/frame-audit.csv',rows)

if __name__=='__main__': main(sys.argv[1],sys.argv[2:])

