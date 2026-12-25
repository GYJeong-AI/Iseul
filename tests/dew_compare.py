#!/usr/bin/python3
"""Pixel comparison of real matrix captures, no resampling, masks or alignment."""
import argparse
import json
import subprocess
from pathlib import Path
from PIL import Image, ImageChops

def read(path):
    return json.loads(path.read_bytes())

def diff(a,b):
    assert a.size==b.size
    delta=ImageChops.difference(a,b)
    peak=ImageChops.lighter(*delta.split()[:2])
    peak=ImageChops.lighter(peak,delta.split()[2])
    hist=peak.histogram()
    return dict(changed=sum(hist[1:]),above8=sum(hist[9:]),peak=peak.getextrema()[1],
                bounds=peak.getbbox(),pixels=sum(hist))

def chrome(path,box):
    with Image.open(path) as im:
        return im.convert('RGB').crop(box)

def pair(before,after,browser,mode,theme):
    # Include the native 1 px separator. The fixture starts at y=73/85.
    height=73 if browser=='snap' else 85
    case=dict(browser=browser,scheme=theme,mode=mode,before=before.name,after=after.name)
    conditions=[]
    for folder in before,after:
        env=read(folder/'environment.json')
        assert env['scheme']=='prefer-'+theme and env['scale']==1 and env['monitor']=='1440x900@120'
        assert env['blur'] and env['native_gl'] and bool(env['snap_binary'])==(browser=='snap')
        cfg=tuple(env.get(k) for k in ('browser_version','snap_revision','text_scale','x11','browser_rootfs'))
        assert read(folder/'run.json')['passed']
        info=read(folder/'dew.json')
        assert info['hz']==120 and all(x['bounds']==[183,91,1072,700] for x in info['starts'])
        conditions.append(cfg+(info.get('renderNode'),))
    assert conditions[0]==conditions[1],conditions
    case['renderer']='NVIDIA' if conditions[0][-1] else 'llvmpipe'
    box=(183,91,1255,91+height)
    for key,name,area in [('chrome',mode,box),('hover',mode+'-hover',(0,0,185,height)),
                          ('focus',mode+'-focus',(0,0,1072,170)),
                          ('page',mode,(183,91+height,1255,91+700))]:
        images=[chrome(folder/(name+'.png'),area) for folder in (before,after)]
        case[key]=diff(*images)
    case['stockContent']=diff(*(chrome(after/(m+'.png'),(183,91+height,1255,91+692))
                                for m in ('original',mode)))
    return case

def sheet(base,dest,rows,browser):
    # ImageMagick only places original 1:1 crops next to each other with labels.
    cmd=['magick','-background','#141a23','-fill','#e7edf7','-font','DejaVu-Sans',
         '-pointsize','19','-gravity','West']
    name='Firefox 162.0.1 · Snap binary' if browser=='snap' else 'Firefox ESR 153.9.0 · Debian'
    height=73 if browser=='snap' else 85
    def label(size,text):cmd.extend(['-size',size,'label:  '+text,'+size'])
    label('2168x52',name+' · '+rows[0]['renderer']+'    /    Wayland · virtual 1440×900 · 120 Hz · 100% · 1072×700 at (183, 91) · Blur my Shell 78 · static · opacity 255')
    cmd.append('(')
    label('1096x36','Before    /    Aurora 0.2.2-beta.1')
    label('1072x36','After    /    Iseul 1.0.0')
    cmd.extend(['+append',')'])
    for entry in rows:
        mode=entry['mode']
        if mode in ('original','remove'):continue
        label('2168x38',entry['scheme'].title()+'    ·    '+dict(opaque='Opaque',alpha='Translucent',glass='Glass')[mode]+
              '    /    RGB changed pixels   '+str(entry['chrome']['changed']))
        cmd.append('(')
        for side in ('before','after'):
            cmd.extend(['(',str(base/entry[side]/(mode+'.png')),'-gravity','NorthWest',
                        '-crop',f'1072x{height}+183+91','+repage','-gravity','West',')'])
            if side=='before':cmd.extend(['-size','24x'+str(height),'xc:#141a23','+size'])
        cmd.extend(['+append',')'])
    cmd.extend(['-append','-bordercolor','#141a23','-border','20',str(dest/('chrome-'+browser+'.png'))])
    subprocess.run(cmd,check=True)
    with Image.open(dest/('chrome-'+browser+'.png')) as image:
        y=20+52+36+38
        for entry in rows:
            if entry['mode'] in ('original','remove'):continue
            for x,key in [(20,'before'),(1116,'after')]:
                expected=chrome(base/entry[key]/(entry['mode']+'.png'),(183,91,1255,91+height))
                assert not diff(image.convert('RGB').crop((x,y,x+1072,y+height)),expected)['changed']
            y+=height+38

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('root',type=Path,help='Evidence root containing dew-* matrix sessions')
    parser.add_argument('dest',type=Path)
    parser.add_argument('--before',default='dew-aurora-{browser}-{theme}2')
    parser.add_argument('--after',default='dew-iseul-{browser}-{theme}-01')
    parser.add_argument('--after-esr',help='Optional label when ESR ran in a separate batch')
    parser.add_argument('--esr-light-suffix',default='',help='Suffix for *both* arms in a paired repeat')
    args=parser.parse_args()
    args.dest.mkdir(parents=True,exist_ok=True)
    all_rows=[]
    for browser in ['snap','esr']:
        rows=[]
        for theme in ['light','dark']:
            label=args.after_esr if args.after_esr and browser=='esr' else args.after
            suffix=args.esr_light_suffix if (browser,theme)==('esr','light') else ''
            folders=[args.root/(field.format(browser=browser,theme=theme)+suffix) for field in (args.before,label)]
            for mode in ['original','opaque','alpha','glass','remove']:
                r=pair(*folders,browser,mode,theme)
                rows.append(r)
                print(browser,theme,mode,*[r[k]['changed'] for k in ('chrome','hover','focus','page','stockContent')])
        sheet(args.root,args.dest,rows,browser)
        all_rows.extend(rows)
    (args.dest/'pixels.json').write_text(json.dumps(all_rows,indent=2)+'\n')
    if any(r[k]['changed'] for r in all_rows for k in ('chrome','hover','focus','page','stockContent')):
        print('Review nonzero differences and their bounding boxes in pixels.json')
if __name__=='__main__':main()
