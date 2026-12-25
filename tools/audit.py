#!/usr/bin/python3
"""Read-only inventory of the v41 tree. No execution or import of old files."""
import hashlib
import json
from pathlib import Path
import re
import sys
import xml.etree.ElementTree as ET

BASE = Path(__file__).resolve().parents[1]
OLD = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else BASE.parent / "background"
files = {}
results = {}
keys = {}
for schema_file in sorted((OLD / "schemas").glob("*.xml")):
    schema = ET.parse(schema_file).getroot().find("schema")
    for key in schema.findall("key"):
        keys[key.get("name")] = dict(schema=schema.get("id"), type=key.get("type"),
                                    default=key.findtext("default"), choices=[i.get("value") for i in key.findall("./choices/choice")],
                                    limits=next((item.attrib for item in key.findall("range")), {}), consumers=[])
for path in sorted(OLD.rglob("*")):
    if path.is_symlink() or not path.is_file():
        continue
    relative = path.relative_to(OLD)
    category = relative.parts[0]
    if category in ("artifacts", "dist"):
        if path.suffix.lower() in (".json", ".md", ".txt", ".log", ".csv") and path.stat().st_size <= 4*1024*1024:
            text = path.read_text(errors="replace")
            results[str(relative)] = {
                "bytes": path.stat().st_size,
                "sha256": hashlib.sha256(text.encode()).hexdigest(),
                "signals": {term: len(re.findall(r"\b"+term+r"\b", text, re.I))
                            for term in ["pass", "passed", "failed", "NOT_RUN", "critical", "warning", "skipped"]}}
        continue
    if "__pycache__" in relative.parts or ".git" in relative.parts:
        continue
    data = path.read_bytes()
    row = dict(sha256=hashlib.sha256(data).hexdigest(), bytes=len(data))
    files[str(relative)] = row
    if path.suffix in (".png",".jpg",".so",".compiled",".svg"):
        continue
    text = data.decode(errors="replace")
    row["lines"] = len(text.splitlines())
    row["imports"] = sorted(set(re.findall(r"(?:from|import)\s+['\"]([^'\"]+)['\"]",text)))
    row["entrypoints"] = sorted(set(re.findall(r"(?:class |def |function )(\w+)",text)))
    row["controls"] = sorted(set(re.findall(r"\b(?:St|Gtk|Adw|Clutter|Gio|Gst)\.\w+", text)))
    row["signals"] = sorted(set(re.findall(r"\b(?:connect|on)\(\s*['\"]([^'\"]+)['\"]",text)))
    if category not in ("schemas","tests","docs","artifacts","dist") and path.suffix in (".js",".py",".c"):
        for key, record in keys.items():
            if key in text:
                record["consumers"].append(str(relative))
inventory = dict(files=files, settings=keys, historicalEvidence=results)
target = BASE/"evidence"/"v41-inventory.json"
if target.exists():
    before = json.loads(target.read_text())
    if before != inventory:
        raise SystemExit("Source or historical evidence has changed since baseline. Inspect before continuing.")
    print("Baseline manifests match.")
else:
    target.write_text(json.dumps(inventory, ensure_ascii=False, indent=2))
print(len(files),"files",sum(row.get("lines",0) for row in files.values()),"lines",len(keys),"keys",len(results),"historical result files")
