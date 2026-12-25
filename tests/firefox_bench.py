#!/usr/bin/python3
"""Adapter-only timings in disposable homes, separate from browser performance.

Use the verified package from before the change as --before. Both sides get
the same custom files and their own glass payload. No-op calls must preserve
all data and return unchanged. Raw per-process observations are retained.
"""
import argparse
from functools import lru_cache
import json
from pathlib import Path
import resource
import statistics
import subprocess
import tempfile
import time

ROOT=Path(__file__).resolve().parents[1]
CURRENT=ROOT/'build/desktop-widgets-next@local'

@lru_cache
def adapter(engine):
    launcher=(engine/'studio/firefox_page.py').read_text()
    for flags in (['-E','-S','-B'],['-B']):
        prefix=['/usr/bin/python3',*flags]
        if 'argv=['+','.join(repr(v) for v in prefix)+',BRIDGE]' in launcher:
            return [*prefix,str(engine/'platform/firefox/bridge.py')]
    raise ValueError('Review unrecognized adapter launch command')
def cpu():
    value=resource.getrusage(resource.RUSAGE_CHILDREN)
    return value.ru_utime+value.ru_stime

def call(home,engine,item=None):
    assert home.name.startswith('synthetic-') and home.parent.name.startswith('iseul-adapter-')
    argv=adapter(engine).copy()
    if item:argv+=['--commit']
    opts=dict(input=json.dumps(item) if item else None,text=True,check=True,capture_output=True,
              cwd=home,timeout=15,env={'HOME':str(home),'PATH':'/usr/bin:/bin','LANG':'C.UTF-8'})
    before=cpu()
    start=time.perf_counter_ns()
    r=subprocess.run(argv,**opts)
    wall=(time.perf_counter_ns()-start)/1e6
    used=(cpu()-before)*1000
    assert not r.stderr,r.stderr
    return json.loads(r.stdout),{'wallMs':wall,'cpuMs':used}

def prepare(root,label,engine,count):
    home=root/('synthetic-'+label+str(count))
    profile=home/'.mozilla/firefox'
    profile.mkdir(parents=True)
    entries=[]
    for i in range(count):
        p=profile/str(i)
        (p/'chrome').mkdir(parents=True)
        (p/'chrome/userChrome.css').write_bytes(b'/* test style */\n')
        (p/'chrome/userContent.css').write_bytes(b'/* local file */\n')
        (p/'user.js').write_bytes(b'user_pref("lab.original",true);\n')
        (p/'prefs.js').write_bytes(b'// test\n')
        (p/'.parentlock').touch()
        entries.append(f'[Profile{i}]\nName=Lab{i}\nPath={i}\nIsRelative=1\n')
    (profile/'profiles.ini').write_text(''.join(entries))
    for row in call(home,engine)[0]['profiles']:
        assert call(home,engine,dict(path=row['path'],mode='glass',stamp=row['stamp']))[0]=={'status':'changed'}
    rows=call(home,engine)[0]['profiles']
    assert len(rows)==count and all(r['mode']=='glass' and r.get('current',True) for r in rows)
    return home,engine,dict(path=rows[0]['path'],stamp=rows[0]['stamp'],mode='glass')

def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--before',type=Path,required=True)
    parser.add_argument('--after',type=Path,default=CURRENT)
    parser.add_argument('--runs',type=int,default=15)
    parser.add_argument('--report',type=Path,required=True)
    args=parser.parse_args()
    assert 3<=args.runs<=100 and not args.report.exists()
    samples=[]
    with tempfile.TemporaryDirectory(prefix='iseul-adapter-') as d:
        for count in [1,8]:
            engines={k:prepare(Path(d),k,v.resolve(),count)
                     for k,v in [('before',args.before),('after',args.after)]}
            for mode in ('query','noop'):
                for i in range(args.runs+1):
                    for k in (['after','before'] if i%2 else ['before','after']):
                        home,engine,item=engines[k]
                        result,row=call(home,engine,item if mode=='noop' else None)
                        if mode=='query':
                            assert len(result['profiles'])==count
                            assert all(r['mode']=='glass' and r.get('current',True) for r in result['profiles'])
                        else:
                            assert result=={'status':'unchanged'}
                        if i:samples.append(dict(row,arm=k,profiles=count,action=mode,run=i))
                for k in engines:
                    rows=[r for r in samples if r['arm']==k and r['profiles']==count and r['action']==mode]
                    print(count,mode,k,'wall/cpu median ms',*(round(statistics.median(r[m] for r in rows),3)
                                                              for m in ['wallMs','cpuMs']),flush=True)
    args.report.write_text(json.dumps(samples,indent=1)+'\n')
if __name__=='__main__':main()
