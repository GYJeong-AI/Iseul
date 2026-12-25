#!/usr/bin/python3
"""Verify an actual imported custom style renders before, during and after Aurora."""
import argparse
import json
from pathlib import Path
from dew_compare import chrome,diff,read
from dew_recheck import evaluate


def check(folder,standard):
    height,*other=evaluate(folder,'custom')
    bounds=(183,91,1255,91+height)
    variants=['original','glass','alpha','remove']
    tops=[chrome(folder/(n+'.png'),bounds) for n in variants]
    old=(226,10,222)
    new=(10,211,200)
    counts=[]
    for im,name in zip(tops,variants):
        hist={rgb:amount for amount,rgb in im.getcolors(im.width*im.height)}
        colors=[hist.get(c,0) for c in ((255,96,88),(40,200,64),(254,188,46))]
        expected=chrome(standard/(name+'.png'),bounds)
        # Compare against the same active material without the user's tint.
        # Only the user's menu-button outline should introduce a visible delta.
        top=diff(im.crop((0,0,1020,height)),expected.crop((0,0,1020,height)))
        controls=diff(im.crop((1020,0,1072,height//2)),expected.crop((1020,0,1072,height//2)))
        counts.append(dict(tag=name,beforeColor=hist.get(old,0),editedColor=hist.get(new,0),
                           nativeDots=colors,unaffectedTop=top,controlArea=controls))
    # The menu button box-shadow belongs only to the supplied user sheet.
    restored=diff(tops[0],tops[-1])
    pages=[chrome(folder/(n+'.png'),(183,91+height,1255,91+692)) for n in variants]
    web=[diff(pages[0],img) for img in pages[1:]]
    button=0
    native=[]
    unknown=[]
    # The border changes from one exact RGB triplet to another. Account for
    # every other changed pixel. Repeated unthemed launches can also differ
    # in the rounded native corners by one channel level.
    for y in range(height):
        for x in range(tops[0].width):
            a=tops[0].getpixel((x,y))
            b=tops[-1].getpixel((x,y))
            if a==b:continue
            if x>1000 and y>height//3 and a==old and b==new:
                button+=1
            elif y<8 and (x<8 or x>=tops[0].width-8) and max(abs(c-d) for c,d in zip(a,b))==1:
                native.append([x,y])
            else:unknown.append([x,y])
    result=dict(styles=counts,restored=restored,web=web,buttonPixels=button,
                nativeCornerPixels=native,unexplainedPixels=unknown)
    (folder/'custom-result.json').write_text(json.dumps(result,indent=1)+'\n')
    print(folder.name,[c['nativeDots'] for c in counts],restored)
    assert 'PASS restored chrome inode' in (folder/'remove-theme.log').read_text()
    assert all(c['beforeColor']>80 and c['editedColor']==0 for c in counts[:2])
    assert all(c['editedColor']>80 and c['beforeColor']==0 for c in counts[2:])
    assert all(not pair['changed'] for pair in web)
    assert not unknown and button==counts[0]['beforeColor']==counts[-1]['editedColor'],restored
    assert restored['changed']==button+len(native) and restored['above8']==button
    assert all(c['beforeColor']+c['editedColor']==button for c in counts)
    assert all(c['unaffectedTop']['peak']<=1 and c['controlArea']['peak']<=1 for c in counts)
    assert all(min(c['nativeDots'])>75 for c in counts[1:3])
    assert all(max(c['nativeDots'])==0 for c in counts[::3])
    print('PASS',folder.name,'relative import, existing CSS edit, original restoration and web pixels')


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('dirs',type=Path,nargs='+')
    parser.add_argument('--standard',default='dew-matrix-iseul-{browser}-light')
    args=parser.parse_args()
    for directory in args.dirs:
        browser='snap' if read(directory/'environment.json')['snap_binary'] else 'esr'
        ref=directory.parent/args.standard.format(browser=browser)
        assert evaluate(directory,'custom')==evaluate(ref,'matrix')
        check(directory,ref)
