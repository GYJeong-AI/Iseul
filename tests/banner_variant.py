#!/usr/bin/env python3
"""Alternate fixed nine-tap sampling experiment in a throwaway build copy."""
import json,hashlib,sys,shutil
from pathlib import Path
root=Path(__file__).resolve().parents[1]/'build/variants'
src=root/sys.argv[1]
dest=root/(sys.argv[1]+'-single')
if src.resolve().parent!=root.resolve() or not (src/'checksums.json').is_file():raise ValueError(src)
shutil.copytree(src,dest)
key='platform/core/glassSurface.js'
p=dest/key
text=p.read_text()
old="} else if(!scene || this.role==='popup'||this.role==='notification') {"
assert text.count(old)==1
text=text.replace(old,"} else if(!scene || this.role==='popup') {").replace(
    'wantScene && (this.chrome || osd);',"wantScene && (this.chrome || osd || this.role==='notification');")
p.write_text(text)
p=dest/'checksums.json'
hashes=json.loads(p.read_bytes())
hashes[key]=hashlib.sha256(text.encode()).hexdigest()
p.write_text(json.dumps(hashes,sort_keys=True,indent=2)+'\n')
print(dest)

