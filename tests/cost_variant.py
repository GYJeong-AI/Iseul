#!/usr/bin/python3
"""Optional probe, only in an explicitly named experiment copy."""
import hashlib,json,shutil,sys
from pathlib import Path
root=Path(__file__).resolve().parents[1]/'build/variants'
base=root/sys.argv[1]
deep='--detail' in sys.argv
dest=root/(sys.argv[1]+('-detail' if deep else '-timed'))
if base.resolve().parent!=root.resolve() or not (base/'checksums.json').is_file(): raise ValueError(base)
shutil.copytree(base,dest)
source=Path('platform/core/levelLens.js')
f=dest/source
text=f.read_text()
hook="        if(!enabled||failed)return;"
guard='''        const probe=global._dwnProbe;
        const t0=GLib.get_monotonic_time();
        if(probe?.bypass)return;'''
assert text.count(hook)==1
text=text.replace(hook,hook+'\n'+guard)
right="    });\n    life.add(()=>area.disconnect(handle));"
assert text.count(right)==1
text=text.replace(right,"        if(probe)probe.times.push(GLib.get_monotonic_time()-t0);\n"+right)
if deep:
    markers=['const cr=area.get_context();','// Diffuse contact','// Slight magnification','// Transmit the blue',
             'cr.fillPreserve();','cr.stroke();\n        if(!osd','cr.$dispose();']
    if 'function glass(area,cr' in text:
        markers=['const cr=area.get_context();','// BarLevel uses','// Slight magnification',
            'glass(area,cr,x,y,w,h,scale,lift,osd,cap,cache);','cr.$dispose();']
    for name in markers:
        assert name in text,name
        text=text.replace(name,"global._dwnProbe?.current?.push(GLib.get_monotonic_time());\n        "+name,1)
    text=text.replace('const y=(height-h)/2;','const y=(height-h)/2; if(global._dwnProbe?.current)global._dwnProbe.current[0]=x;')
    text=text.replace('if(probe?.bypass)return;',"""if(probe?.bypass)return;
        if(probe)probe.current=[null,t0];""")
    text=text.replace('if(probe)probe.times.push(GLib.get_monotonic_time()-t0);',"""
        if(probe){
            const t1=GLib.get_monotonic_time();
            probe.times.push(t1-t0);
            probe.parts.push([...probe.current,t1]);
        }""")
f.write_text("import GLib from 'gi://GLib';\n"+text)
p=dest/'checksums.json'
manifest=json.loads(p.read_bytes())
manifest[str(source)]=hashlib.sha256(f.read_bytes()).hexdigest()
p.write_text(json.dumps(manifest,sort_keys=True,indent=2)+'\n')
print(dest)
