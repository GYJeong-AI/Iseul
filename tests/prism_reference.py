#!/usr/bin/env python3
"""Optional local comparison. Only a SHA-pinned, supplied reference is accepted.
Do not package the private sheet with release archives. Verify every screenshot
and integral enlargement using the source pixels as the authority."""
from pathlib import Path
import sys, subprocess
from PIL import Image,ImageChops
from prism_visual import base,load,pair,initial
from prism_gallery import note
from prism_palette import REFERENCE
from prism_audit import sha

def sheet(v, original):
    assert sha(original)==REFERENCE
    target=sha(base/'build/variants'/('prism-'+v)/'checksums.json')
    dest=base/'evidence/prism-project/reference-comparison.png'
    command=['magick','-size','1280x524','xc:#101923','-gravity','NorthWest']
    checks=[]
    def label(x,y,string,pt=15,ink='#F5F8FF',bold=False):
        command.extend(note(string,x,y,pt,ink,bold))
    def paste(src,bounds,l,t,scale=1):
        x,y,w,h=bounds
        command.extend(['(',str(src),'-crop',f'{w}x{h}+{x}+{y}','+repage'])
        if scale!=1:command.extend(['-sample',f'{scale*100}%'])
        command.extend([')','-geometry',f'+{l}+{t}','-composite'])
        checks.append((src,bounds,l,t,scale))
    label(20,10,'Iseul   ·   스위치와 슬라이더',23,bold=True)
    label(20,48,'왼쪽은 참고 사진 원본입니다.  앱은 GNOME 50.1  ·  Wayland 격리  ·  RTX 3060  ·  1440 × 900  ·  60 Hz  ·  100%',14,'#B9C6D8')
    label(20,89,'참고 사진   06',18,bold=True)
    label(20,120,'328 × 312   ·   제공된 원본',14,'#B9C6D8')
    paste(original,(0,0,328,312),20,157)
    label(20,485,'트랙  #449CEA     ·     켜짐  #57BB5B',15,'#C8E3FB',True)
    for index,(app,quick) in enumerate(zip(pair('studio-controls',v),pair('controls',v))):
        x=369+450*index
        identity=[initial,target][index]
        for source in [app,quick]:
            env=load(source,'environment')
            assert env['build_manifest']==identity and env['native_gl'] and env['gnome']=='GNOME Shell 50.1'
            assert env['monitor']=='1440x900' and env['scale']==1 and not env['display_scale']
        accent='#88C9FF' if index else '#F5F8FF'
        label(x,89,['수정 전   Desktop Widgets Next','수정 후   Iseul'][index],18,accent,True)
        timing=load(app,'shot-times-ms')['material-light'][0]
        label(x,120,f'1.0.0  ·  {identity[:10]}   /   설정 앱   +{timing/1000:.3f} s',14,'#B9C6D8')
        c=load(app,'bounds')['material-light']['c']
        src=app/'material-light.png'
        ax,ay,w,h=c['switch/calendar-visible']
        # Leave text off the 2x crop. Keep the entire switch's shadows.
        paste(src,(ax+w//2-35,ay+h//2-19,70,38),x,157,2)
        label(x+158,178,'켜진 스위치   ·   2배 확대',15,accent)
        ax,ay,w,h=c['scale/common-glass-radius']
        paste(src,(ax-10,ay+h//2-24,408,48),x,246)
        a,b,w,h=load(quick,'controls')['light-rest']['slider']['slider']
        stamp=load(quick,'shot-times-ms')['light-rest'][0]
        label(x,317,f'빠른 설정   ·   음량과 밝기   +{stamp/1000:.3f} s',15,accent,True)
        paste(quick/'light-rest.png',(a-54,b+h//2-32,430,115),x,348)
        label(x,485,'슬라이더와 빠른 설정   ·   원본 크기',14,'#B9C6D8')
    subprocess.run(command+['-strip','PNG24:'+str(dest)],check=True)
    with Image.open(dest) as out:
        for p,(x,y,w,h),l,t,f in checks:
            with Image.open(p) as inp:
                assert x>=0 and y>=0 and x+w<=inp.width and y+h<=inp.height
                expected=inp.convert('RGB').crop((x,y,x+w,y+h))
                if f!=1:expected=expected.resize((w*f,h*f),Image.Resampling.NEAREST)
                actual=out.crop((l,t,l+w*f,t+h*f))
                assert ImageChops.difference(expected,actual).getbbox() is None
    print('verified',len(checks),'crops',dest.name)

if __name__=='__main__':sheet(sys.argv[1],Path(sys.argv[2]))
