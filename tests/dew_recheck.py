#!/usr/bin/python3
"""Actual restarts after same-version content updates and contrast fallback."""
import argparse
import json
from pathlib import Path
import subprocess

from dew_compare import chrome, diff, read


def evaluate(folder,plan):
    assert read(folder/'run.json')['passed']
    env=read(folder/'environment.json')
    run=read(folder/'dew.json')
    assert run['plan']==plan and run['hz']==120
    assert all(start['bounds']==[183,91,1072,700] for start in run['starts'])
    height=73 if env['snap_binary'] else 85
    if plan=='access':
        assert env['detail'] and 'forced=true reduced=true' in read(folder/'media-query.json')['label']
    if plan=='reduced':
        assert not env['detail'] and 'forced=false reduced=true' in read(folder/'media-query.json')['label']
    return (height,env.get('snap_revision'),env['scheme'],env['monitor'],env['scale'],
            env.get('browser_nvidia'),run['renderNode'],env['browser_rootfs'])


def reload_test(folder):
    height,*config=evaluate(folder,'reload')
    def region(name):
        return (0,0,185,height) if name.endswith('-hover') else (183,91,1255,91+height)
    def compare(a,b):
        return diff(*(chrome(folder/(name+'.png'),region(name)) for name in [a,b]))
    values=dict(
        css=compare('glass','test-css'),
        glyph=compare('test-css-hover','test-svg-hover'),
        staticUnchangedOnGlyphUpdate=compare('test-css','test-svg'),
        reverted=compare('glass','test-return'),
        revertedHover=compare('glass-hover','test-return-hover'),
        removed=compare('original','remove'))
    # Retain the unmodified results even if exact-pixel checks fail.
    (folder/'update-pixels.json').write_text(json.dumps(values,indent=2)+'\n')
    # Only a 12px dot and the hovered 10px vector should be different.
    for key,width,minimum in [('css',1072,65),('glyph',185,6)]:
        box=values[key]['bounds']
        assert box and box[0]>width-60 and box[2]-box[0]<=14 and box[3]-box[1]<=14,values
        assert values[key]['above8']>=minimum,values
    assert all(item['changed']==0 for key,item in values.items() if key not in ('css','glyph')),values
    print('PASS',folder.name,'CSS',values['css']['changed'],'SVG',values['glyph']['changed'])


def reduced(before,after,dest):
    config=evaluate(before,'reduced')
    assert config==evaluate(after,'reduced')
    checks={}
    names=['initial','forced-focus','forced-hover','forced-keyboard']
    if all((d/'settled-hover.png').exists() for d in (before,after)):names.append('settled-hover')
    for name in names:
        checks[name]=diff(*(chrome(d/(name+'.png'),(183,91,1255,91+config[0])) for d in (before,after)))
    dest.write_text(json.dumps(dict(inputs=[before.name,after.name],conditions=config,checks=checks),indent=2)+'\n')
    assert all(result['changed']==0 for result in checks.values()),checks
    print('PASS',after.name,len(checks),'comparisons with reduced motion and regular contrast')


def contrast(before,stock,after,dest):
    sources=[before,stock,after]
    configs=[evaluate(d,'access') for d in sources]
    assert configs[0]==configs[1]==configs[2]
    height=configs[0][0]
    checks={}
    for name in ['initial','forced-focus','forced-hover','forced-keyboard']:
        images=[chrome(d/(name+'.png'),(183,91,1255,91+height)) for d in sources]
        checks[name]={'priorVsStock':diff(images[0],images[1]),'candidateVsStock':diff(images[2],images[1])}
    (dest.with_suffix('.json')).write_text(json.dumps(dict(inputs=[d.name for d in sources],
        conditions=configs[0],checks=checks),indent=2)+'\n')
    assert all(c['candidateVsStock']['changed']==0 for c in checks.values()),checks
    assert checks['initial']['priorVsStock']['changed']>0,checks
    command=['magick','-background','#141a23','-fill','#e7edf7','-font','DejaVu-Sans',
             '-pointsize','18','-gravity','West']
    def label(text):
        command.extend(['-size','1072x40','label:  '+text,'+size'])
    binary='Firefox Snap 162.0.1' if height==73 else 'Firefox ESR 153.9.0'
    label(binary+'   ·   GTK HighContrast   ·   Wayland   ·   virtual 1440×900   ·   120 Hz   ·   100%')
    for index,(folder,title) in enumerate(zip(sources,['Before    /    Aurora','Reference    /    Firefox','After    /    Iseul 1.0.0'])):
        label(title)
        command.extend(['(',str(folder/'initial.png'),'-gravity','NorthWest','-crop',
                        f'1072x{height}+183+91','+repage','-gravity','West',')'])
    command.extend(['-append','-bordercolor','#141a23','-border','16',str(dest)])
    subprocess.run(command,check=True)
    for index,folder in enumerate(sources):
        y=16+80+index*(height+40)
        actual=chrome(dest,(16,y,16+1072,y+height))
        assert not diff(actual,chrome(folder/'initial.png',(183,91,1255,91+height)))['changed']
    print('PASS',after.name,'4 native-chrome comparisons',checks['initial'])


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    sub=parser.add_subparsers(required=True,dest='kind')
    sub.add_parser('reload').add_argument('folders',nargs='+',type=Path)
    motion=sub.add_parser('reduced')
    for arg in ['before','after','dest']:motion.add_argument(arg,type=Path)
    acc=sub.add_parser('contrast')
    for name in ['before','stock','after','dest']:acc.add_argument(name,type=Path)
    args=parser.parse_args()
    if args.kind=='reload':
        for f in args.folders:reload_test(f)
    elif args.kind=='reduced':reduced(args.before,args.after,args.dest)
    else:contrast(args.before,args.stock,args.after,args.dest)
