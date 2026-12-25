#!/usr/bin/python3
"""Report anonymous edge classes for test buttons in a disposable Shell.

Only the private caller's JS heap is examined. A reference graph is a
snapshot, not proof of a leak. Skip weak maps, atoms and all string contents.
"""
from pathlib import Path
from collections import deque,Counter,defaultdict
import json,os,re,sys

def paths(file):
    marked={}
    roots={}
    back=defaultdict(list)
    cells={}
    graph=False
    current=None
    with file.open('rb') as stream:
        for line in stream:
            if line.startswith(b'=========='):
                graph=True
                continue
            if line.startswith(b'0x'):
                parts=line.split(maxsplit=3)
                if len(parts)<3:continue
                current=int(parts[0],16)
                if graph:
                    name=parts[2]
                    cells[current]=name
                elif parts[2] not in [b'Atom',b'pinned',b'hashmap']:
                    roots[current]=b' '.join(parts[2:]).strip()
                continue
            if not graph or not line.startswith(b'> 0x') or current is None:continue
            edge=line[2:].split(maxsplit=2)
            if len(edge)<3:continue
            key=edge[2].strip()
            if key==b'__iseulPanelDetachProbe':
                marked[current]='button'
            if key==b'__iseulMenuDetachProbe':
                marked[current]='menu'
            if key in (b'shape',b'base',b'group',b'script',b'atom',b'type',b'prototype') or b'weak' in key.lower():continue
            back[int(edge[0],16)].append((current,key))
    # No addresses, application values, arbitrary property names or functions.
    edges={b'object',b'callee',b'closure',b'environment',b'enclosing',b'parent',b'parent env',
        b'parentEnvironment',b'callback',b'menu',b'_menu',b'metrics',b'shortcut',b'panel',b'sourceActor',
        b'_sourceActor',b'_delegate',b'_button',b'this',b'thisv',b'target',b'map key',b'map value',
        b'_signals',b'_signalConnections',b'_eventEmitters',b'bound this',b'bound target',b'bound arg',
        b'promise',b'result',b'_parent',b'wrapped',b'wrappedJSObject',b'actor',b'_box',b'scope',
        b'args',b'data',b'async',b'activeMenu',b'global',b'receiver',b'owner',b'button',b'container'}
    def edge_name(s):
        if s in edges:return s.decode()
        if re.fullmatch(rb'(?:objectElements\[|element\[)?[0-9]+\]?',s):return 'element'
        return 'field'
    def cell_name(v):
        s=cells.get(v,b'')
        if s in (b'Object',b'WeakRef',b'With',b'Block',b'LexicalEnvironment',b'Call',b'Function',
                  b'Array',b'Promise',b'Proxy',b'AsyncFunction',b'Set',b'Map',b'WeakMap'):
            return s.decode()
        if s.startswith((b'Gjs_',b'GObject_',b'St_',b'Clutter_',b'Gjs')):return 'native'
        return 'other'
    def root_name(text):
        if b'global' in text.lower():return 'global'
        if b'closure' in text.lower():return 'closure'
        if b'wrapper' in text.lower():return 'wrapper'
        if b'GObject' in text or b'toggle' in text:return 'GObject'
        if b'JSContext' in text or b'stack' in text.lower():return 'stack'
        if b'promise' in text.lower():return 'promise'
        if b'keep' in text.lower() or b'WeakRef' in text:return 'temporary'
        return 'other'
    def locate(tag):
        seen={tag}
        q=deque([(tag,[cell_name(tag)])])
        while q:
            key,parts=q.popleft()
            if key in roots:return ' > '.join([root_name(roots[key]),*parts])
            if len(parts)>60 or cells.get(key)==b'WeakRef':continue
            for prior,name in back.get(key,[]):
                if prior not in seen:
                    seen.add(prior)
                    q.append((prior,[cell_name(prior),edge_name(name),*parts]))
        return 'no traced path'
    return dict(markers=len(marked),classes=dict(Counter(marked.values())),
        shortest=dict(Counter(marked[tag]+' / '+locate(tag) for tag in marked)))

def main():
    lab=Path(os.environ['DWN_LAB'])
    assert Path.home()==lab/'user' and os.environ['XDG_RUNTIME_DIR']==str(lab/'runtime')
    assert os.environ['DWN_CASE']=='panel_detach' and os.environ['DWN_NAMES']=='1'
    path=lab/'panel-graph.txt'
    assert path.is_file() and not path.is_symlink()
    try:report=paths(path)
    finally:path.unlink()
    (lab/'result/panel-roots.json').write_text(json.dumps(report,indent=1)+'\n')

if __name__=='__main__':main()
