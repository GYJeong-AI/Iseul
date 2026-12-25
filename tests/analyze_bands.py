#!/usr/bin/python3
"""Uniform upload and partial upload including a glass card and an injected refusal."""
from PIL import Image,ImageChops
from pathlib import Path
import json,sys

def check(path):
    rows=json.loads((path/'band-trial.json').read_text())
    assert len(rows)==5
    def read(name):
        with Image.open(path/(name+'.png')) as rgb:return rgb.convert('RGB')
    previous=read('reference')
    for r in rows:
        i=r['i']
        partial,full=read(f'band-{i}'),read(f'full-{i}')
        delta=ImageChops.difference(partial,full)
        visible=ImageChops.difference(previous,full)
        r['different']=delta.getbbox()
        r['changed']=visible.getbbox()
        assert r['changed'] and r['different'] is None,(path,r)
        previous=full
    (path/'band-results.json').write_text(json.dumps(rows,indent=2))
    print(path.name,len(rows),sum(int(r['accepted']) for r in rows),'updated, pixels equal')

if __name__=='__main__':
    for p in sys.argv[1:]:check(Path(p))
