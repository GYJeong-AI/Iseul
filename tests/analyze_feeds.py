from pathlib import Path
from PIL import Image
import json,sys
from analyze_cards import compare
def analyze(root):
    frames=json.loads((root/'texture.json').read_bytes())['frames']
    report={}
    for row in frames:
        if "state" in row:
            report[row["state"]]=row
            continue
        k=row['label']
        a,b=(Image.open(root/(k+'-'+tag+'.png')).convert("RGB") for tag in ('current','reference'))
        data=report.setdefault(k,{})
        data["pixels"]=compare(a,b)
        print(root.name,k,data["pixels"]["changed"],data.get("repaints",""),round(data.get("cpu",0),2))
    (root/'texture-report.json').write_text(json.dumps(report,indent=2))
if __name__=="__main__":
    for arg in sys.argv[1:]: analyze(Path(arg))
