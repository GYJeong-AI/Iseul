from pathlib import Path
import json, sys
from PIL import Image
from analyze_cards import compare
def analyze(root):
    stats={}
    for row in json.loads((root/'pairs.json').read_text()):
        tag=row['label']
        image=lambda name:Image.open(root/(tag+'-'+name+'.png')).convert("RGB")
        base=image("direct")
        stats[tag]={key:compare(base,image(key)) for key in ["first","idle","repaint","restored"]}
        print(root.name,tag,base.size,*(stat["changed"] for stat in stats[tag].values()))
    (root/'colors.json').write_text(json.dumps(stats,indent=2))
if __name__=='__main__':
    for arg in sys.argv[1:]:analyze(Path(arg))
