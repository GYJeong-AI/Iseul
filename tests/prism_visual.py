#!/usr/bin/env python3
"""Measurement of real stage captures. Never modify or synthesize a frame.
python3 -B tests/prism_visual.py VARIANT OUTPUT_DIRECTORY"""
import hashlib,json,sys,statistics,math
from pathlib import Path
from PIL import Image,ImageStat,ImageChops
from analyze_cast import load
from compare_release import export

base=Path(__file__).resolve().parents[1]
evidence=base/'evidence'
initial='33ebacf3759bbaa0981b5f4bc28f69fee660d489dce4daa86e6f043393575816'
before={'controls':'controls-v1-take2','studio-controls':'studio-controls-v1-take2',
        'osd-scene':'baseline-osd','banner-scene':'banner-scene-v1-take4',
        'terminal-buttons':'terminal-buttons-v1-full','clock':'clock-v1','prism':'base-optics',
        'task-menu':'task-menu-v1','agenda':'agenda-v1-match','terminal-refresh':'terminal-refresh-v1',
        'message-ink':'message-ink-v1-visible', 'message-dark':'message-ink-v1-visible-system-dark',
        'tabs':'base-tabs','tabs-film':'tabs-film-v1','tabs-film-light':'tabs-film-light-v1','motion':'motion-v1','dock-jump':'dock-jump-v1','tour':'tour-v1',
        'page-motion':'page-motion-v1','banner-client':'banner-client-v1-dbus','palette':'palette-v1-120'}
def pair(case,v):
    roots=[evidence/('prism-'+before[case]),evidence/('prism-'+case+'-'+v)]
    if case in ('message-ink','message-dark'):
        roots[1]=evidence/('prism-message-ink-'+v+'-visible'+('-system-dark' if case=='message-dark' else ''))
    if case=='palette': roots[1]=evidence/('prism-palette-'+v+'-120')
    for index,tag in enumerate(['v1',v]):
        trial=evidence/('prism-'+case+'-'+tag+'-serial')
        if (trial/'run.json').exists() and load(trial,'run').get('passed'):
            roots[index]=trial
    if case=='banner-scene':
        matched=[evidence/f'prism-{case}-{tag}-serial-backed' for tag in ('v1',v)]
        if all((r/'run.json').exists() and load(r,'run')['passed'] for r in matched):
            roots=matched
        elif (evidence/('prism-'+case+'-'+v+'-take4')/'run.json').exists():
            roots[1]=evidence/('prism-'+case+'-'+v+'-take4')
    env=[load(p,'environment') for p in roots]
    assert env[0]['build_manifest']==initial
    target=hashlib.sha256((base/'build/variants'/('prism-'+v)/'checksums.json').read_bytes()).hexdigest()
    assert target!=initial and env[1]['build_manifest']==target,roots[1]
    for k in ['monitor','scale','display_scale','wall','scheme','text_scale','native_gl','x11','second','rootfs','case']:
        assert env[0][k]==env[1][k],(k,*[e[k] for e in env])
    for p in roots:assert load(p,'run')['passed'],p
    return roots

def pic(p,tag):return Image.open(p/(tag+'.png')).convert('RGB')
def mean(im):return [round(i,2) for i in ImageStat.Stat(im).mean]
def lum(im):return round(ImageStat.Stat(im.convert('L',(.2126,.7152,.0722,0))).mean[0],3)
def margin(values):
    return [round(v,3) for v in values]
def sliver(im,box):
    x,y,w,h=box
    profile=[lum(im.crop((x+26,y+a,x+w-26,y+a+1))) for a in range(-2,9)]
    edge=round(max(profile[2:4])-sum(profile[7:10])/3,3)
    return dict(x=x,y=y,width=w,height=h,edge_delta=edge,
                **{'row_'+str(i-2):v for i,v in enumerate(profile)})
def color_count(im,rgb,tolerance=0):
    if not tolerance:return sum(c for c,v in im.getcolors(im.width*im.height) if v==rgb)
    return sum(c for c,v in im.getcolors(im.width*im.height) if max(abs(a-b) for a,b in zip(rgb,v))<=tolerance)
def swatches(im,rect):
    x,y,w,h=rect
    im=im.crop((x,y,x+w,y+h))
    return {'blue':color_count(im,(68,156,234)),'green':color_count(im,(87,187,91))}
def edges(r):
    data=load(r,'controls')
    rows=[]
    for mode in ['dark','light']:
        for scene in ('rest','date'):
            name=mode+'-'+scene
            im=pic(r,name)
            parts=data[name]
            cards={'rest':['quick-slider','quick-toggle','quick-toggle-has-menu'],
                   'date':['datemenu-today-button','calendar','events-button','world-clocks-button']}
            for part in cards[scene]:
                for i,box in enumerate(parts.get(part,[])):
                    if part=='quick-toggle' and box[2]<185:continue
                    rows.append(dict(name=name,part=part,index=i,**sliver(im,box),**swatches(im,box)))
    return rows
def backstage(r,case):
    banner=case=='banner-scene'
    rows=load(r,'banners' if banner else 'osd-scenes')
    result=[]
    for info in rows:
        tag=info['name']
        x,y,w,h=info['box']
        raw,shown=pic(r,tag+'-raw'),pic(r,tag)
        if banner:
            roi=(x+w-187,y+53,x+w-41,y+87)
        else:
            roi=(112,46,238,52)
        src,glass=[im.crop(roi) for im in [raw,shown]]
        rec=dict(case=case,name=tag,origin=info['source'],sampled=info['sampled'],rect=str(roi),
            raw_rgb=str(mean(src)),glass_rgb=str(mean(glass)),raw_y=lum(src),glass_y=lum(glass))
        result.append(rec)
    return result
def terminals(r):
    rows=[]
    for i in load(r,'terminals'):
        app=i['app']
        img=pic(r,app+'-'+i['style'])
        x,y,w,h=i['frame']
        # Relative to the real content frame, excluding window shadow.
        rects=[(x+w-a,y+23) for a in ((92,58,24) if app=='gnome-terminal' else (82,55,28))]
        for (cx,cy),action in zip(rects,('minimize','maximize','close')):
            rgb=img.getpixel((cx,cy))
            core=img.crop((cx-3,cy-3,cx+4,cy+4))
            dist=lambda a,b:sum((x-y)**2 for x,y in zip(a,b))**.5
            count=sum(dist(rgb,px)<45 for px in (core.get_flattened_data() if hasattr(core,'get_flattened_data') else core.getdata()))
            scan=lambda hor:sum(dist(rgb,img.getpixel((cx+(k if hor else 0),cy+(0 if hor else k))))<78 for k in range(-11,12))
            rows.append(dict(app=app,style=i['style'],control=action,x=cx,y=cy,rgb='#%02X%02X%02X'%rgb,
                             solid_core_of_49=count,diameter_x=scan(True),diameter_y=scan(False)))
    return rows
def bars(r):
    data=load(r,'bounds')
    rows=[]
    for name in ('home-dark','material-dark','material-light'):
        controls=data[name]['c']
        for k in ('theme-style','theme-color-mode'):
            if k not in controls:continue
            x,y,w,h=controls[k]
            rows.append(dict(page=name,setting=k,left=x,right=x+w,width=w,height=h))
    return rows
def days(r):
    rows=[]
    for q in load(r,'agenda'):
        im=pic(r,q['id']+'-event')
        if 'selected' not in q:continue
        for k in ['selected','today']:
            x,y,w,h=q[k]
            rgb=(68,156,234) if q['id'].startswith('liquid') else ((50,117,221) if k=='selected' else (9,98,205))
            amount=color_count(im.crop((x,y,x+w,y+h)),rgb,4)
            rows.append(dict(style=q['id'],role=k,width=w,height=h,pixels=amount))
    return rows
def descriptions(r):
    # Both original and Iseul are 1120 × 760. Use identical native-pixel
    # interior regions; exclude the pending-change bar, switch and heading.
    details=load(r,'gtk')
    rows=[]
    def linear(u):
        n=u/255
        return n/12.92 if n<=.04045 else ((n+.055)/1.055)**2.4
    for q in details['geometry']:
        tag=q['tag']
        if tag not in ('preview-light','preview-dark','applied-light','applied-dark'):continue
        im=pic(r,tag)
        assert (q['width'],q['height'],im.size)==(1120,760,(1440,900))
        assert q['rows']['theme-enabled']==[321,334,744,60]
        for key,box in [('row',(494,409,688,430)),('group',(494,649,865,670))]:
            crop=im.crop(box)
            colours=crop.get_flattened_data() if hasattr(crop,'get_flattened_data') else crop.getdata()
            v=[sum(k*linear(x) for k,x in zip((.2126,.7152,.0722),c)) for c in colours]
            is_dark=tag.endswith('dark')
            fg=max(v) if is_dark else min(v)
            bg=statistics.median(v)
            rows.append(dict(mode=tag,region=key,crop=box,strongest_text=round(fg,4),
                        median_background=round(bg,4),ratio=round((max(bg,fg)+.05)/(min(bg,fg)+.05),3)))
    assert len(rows)==8
    return rows

def check(out,v):
    out.mkdir(exist_ok=True,parents=True)
    fields={'supporting-text':('palette',descriptions),'edges':('controls',edges),'terminal':('terminal-buttons',terminals),'widths':('studio-controls',bars),
            'dates':('agenda',days),'osd':('osd-scene',lambda r:backstage(r,'osd-scene')),
            'banners':('banner-scene',lambda r:backstage(r,'banner-scene'))}
    for k,(case,fn) in fields.items():
        rows=[]
        for idx,r in enumerate(pair(case,v)):
            obs=fn(r)
            prefix=load(r,'environment')['build_manifest'][:10]
            rows.extend(dict(manifest=prefix,**z) for z in obs)
            if k=='supporting-text' and idx:
                print(prefix,'small labels',[(q['mode'],q['ratio']) for q in obs])
                assert min(i['ratio'] for i in obs)>=4.5
            if k=='edges':
                report=[i for i in obs if i['name'].startswith('dark') and i['blue']<1000]
                print(prefix,'edge deltas',[(i['part'],i['edge_delta']) for i in report])
                if idx:assert all(i['edge_delta']<18 for i in report)
            if k=='terminal':
                result=[i for i in obs if i['style']=='liquid']
                print(prefix,[z['rgb'] for z in result])
                if idx:
                    assert [z['rgb'] for z in result]==['#FFBD44','#57BB5B','#FF615B']*2
                    assert all(z['solid_core_of_49']==49 for z in result)
            if k=='widths':
                result=[i for i in obs if i['page']=='material-dark']
                print(prefix,'widths',[(q['left'],q['right']) for q in result])
                if idx:assert len({(q['left'],q['right']) for q in result})==1
            if k in ('osd','banners'):
                result={i['name']:i for i in obs if i['name'] in ('dark','light','ocean','lemon')}
                print(prefix,k,[z['glass_rgb'] for z in result.values()])
                if idx:
                    assert result['light']['glass_y']-result['dark']['glass_y']>28
                    assert all(z['origin']=='scene' and z['sampled'] for z in result.values())
            if k=='dates' and idx:
                print(prefix,'day colour counts',[q['pixels'] for q in obs])
                assert len(obs)==8 and min(q['pixels'] for q in obs)>20
        export(out/(k+'.csv'),rows)
if __name__=='__main__':check(Path(sys.argv[2]),sys.argv[1])
