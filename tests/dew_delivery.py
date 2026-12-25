#!/usr/bin/python3
"""Validate the offline Firefox review as delivered, including its media index."""
import argparse
from collections import Counter
import csv
from html.parser import HTMLParser
import json
from pathlib import Path
import re
import tarfile
from urllib.parse import unquote, urlsplit

from dew_export import stamps


class Index(HTMLParser):
    def __init__(self):
        super().__init__()
        self.inputs=[]
        self.ids=set()
        self.embedded=[]
        self.collect=False

    def handle_starttag(self,name,attrs):
        pairs=dict(attrs)
        if 'id' in pairs:
            assert pairs['id'] not in self.ids, pairs['id']
            self.ids.add(pairs['id'])
        self.inputs.extend(pairs[k] for k in ('src','href','poster') if k in pairs)
        if name=='script':
            self.collect=pairs.get('id')=='data'

    def handle_data(self,data):
        if self.collect:self.embedded.append(data)

    def handle_endtag(self,name):
        if name=='script':self.collect=False


def rows(path):
    with path.open(encoding='utf-8-sig',newline='') as f:
        return list(csv.DictReader(f))


def verify(d,archive=None):
    """Do not fetch any external resource or execute any content."""
    toplevel=d.parent
    def target(rel):
        uri=urlsplit(rel)
        assert not uri.scheme and not uri.netloc and not uri.query and not Path(uri.path).is_absolute(),rel
        if not uri.path:
            assert uri.fragment in page.ids,rel
            return
        path=(d/unquote(uri.path)).resolve(strict=True)
        assert path.is_relative_to(toplevel) and path.is_file() and path.stat().st_size>0,rel
        return path
    text=(d/'index.html').read_text()
    assert not re.search(r'@@[A-Z]+@@',text)
    page=Index()
    page.feed(text)
    page.close()
    for url in page.inputs:target(url)
    files=[p for p in d.rglob('*') if p.is_file()]
    for p in files:
        assert not p.is_symlink() and p.resolve()==p
        if p.suffix in ('.md','.txt','.csv','.json','.html'):
            s=p.read_text()
            assert not re.search(r'/home/[^/]+/|/run/user/\d+/|/tmp/dwn-lab-[a-z0-9_]{8}/',s),p
            if p.suffix=='.json':json.loads(s)
    data=json.loads(''.join(page.embedded))
    checks=rows(d/'verification.csv')
    assert checks==data['rows']
    status=Counter(item['status'] for item in checks)
    assert set(status)=={'PASS','FAIL','NOT_RUN'}
    group_totals=rows(d/'summary.csv')
    assert {r['항목'] for r in group_totals}=={r['area'] for r in checks}
    for name,count in status.items():
        assert sum(int(r[name]) for r in group_totals)==count
        assert f'{name} {count:,}<' in text
    for item in checks:
        if item['evidence']:target(item['evidence'])
        else:assert item['status']=='NOT_RUN' and item['result']
    total=0
    assert set(data['runs'])=={'snap','esr'}
    for browser,clips in data['runs'].items():
        assert len(clips)==2
        for i,clip in enumerate(clips):
            suffix=('before','after')[i]
            assert clip['src']==f'video/{browser}-{suffix}.mp4'
            video=target(clip['src'])
            frames=rows(target(clip['table']))
            pts=stamps(video)
            assert len(pts)==len(frames)==len(clip['frames'])
            assert len({r['action'] for r in frames})==23
            assert max(abs(float(f['ptsMs'])-t) for f,t in zip(frames,pts))<1.1
            for a,b in zip(frames,clip['frames']):
                assert b==[float(a['ptsMs']),a['action'],float(a['sinceEventMs']),float(a['elapsedMs'])]
            total+=len(pts)
    if archive is not None:
        sub='iseul-1.0.0-validation/docs/firefox-review/'
        with tarfile.open(archive,'r|xz') as tar:
            names={m.name[len(sub):] for m in tar if m.name.startswith(sub) and m.isfile()}
        assert names=={p.relative_to(d).as_posix() for p in files}
    print(json.dumps(dict(counts=status,reviewFiles=len(files),frames=total,checkedArchive=bool(archive)),
                     indent=2))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('review',type=Path)
    parser.add_argument('--archive',type=Path)
    args=parser.parse_args()
    verify(args.review.resolve(strict=True),args.archive)
