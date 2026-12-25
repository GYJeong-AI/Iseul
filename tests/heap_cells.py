#!/usr/bin/python3
"""Retain only aggregate cell counts for the disposable compositor."""
import json,os,re,sys
from pathlib import Path
from collections import Counter

lab=Path(os.environ["DWN_LAB"])
assert Path.home()==lab/"user" and os.environ["XDG_RUNTIME_DIR"]==str(lab/"runtime")
label=sys.argv[1]
assert re.fullmatch("[0-9]{1,3}",label)
source=lab/"cells.txt"
tally=Counter()
sizes=Counter()
functions=Counter()
groups=Counter()
current=0
started=False
with source.open('rb') as stream:
    for line in stream:
        if line.startswith(b'=========='):started=True
        if not started:continue
        if line.startswith(b'# arena '):
            current=int(line.rsplit(b'=',1)[-1])
            continue
        if not line.startswith(b'0x'):continue
        words=line.split(maxsplit=4)
        if len(words)<3:continue
        cat=words[2].decode('ascii','replace')
        name=cat if re.fullmatch("[A-Za-z_][A-Za-z0-9_.$-]{0,80}",cat) else 'other'
        if len(words)>3:
            if name=='Function' and re.fullmatch(rb"[$a-zA-Z_][$a-zA-Z0-9_]{0,64}",words[3]):
                functions[words[3].decode('ascii')]+=1
            if name=='script':
                module=words[3].split(b'/')[-1].split(b':')[0]
                if re.fullmatch(rb"[a-zA-Z0-9_.-]{1,72}\.js",module):
                    groups[module.decode('ascii')]+=1
            if name=='string':
                key=words[3].lstrip(b'<').rstrip(b':')
                if key in (b'linear',b'inline',b'rope',b'fat',b'dependent'):
                    name+='.'+key.decode()
        tally[name]+=1
        sizes[name]+=current
source.unlink()
(lab/'result'/('cells-'+label+'.json')).write_text(json.dumps({
    'counts':tally,'size':sizes,'functions':functions,'sources':groups
},indent=1,sort_keys=True))
