#!/usr/bin/python3
"""Compare the emitted Shell model and Studio model on identical work areas."""
import json,random,sys,subprocess
from pathlib import Path
BASE=Path(__file__).resolve().parent.parent
sys.path.insert(0,str(BASE/'studio'))
from packing import model
NAMES=('calendar','todo','storage','folders','network','weather','music')
SIZES=((320,262),(320,210),(245,215),(245,134),(245,166),(245,107),(460,209))
PROBE=r'''
import {layout} from './build/desktop-widgets-next@local/shell/domain.js';
import {readFileSync} from 'node:fs';
const output=[];
for (const record of JSON.parse(readFileSync(0))) {
    const {id,width,height,items,saved}=record;
    const screen={index:0,connector:"eDP-1",primary:true,x:0,y:0,width,height};
    const rows=layout(Object.entries(items).map(([id,[width,height]])=>({id,width,height})),[screen],saved);
    output.push(Object.fromEntries(rows.map(p=>[p.id,[p.x,p.y,p.width,p.height]])));
}
console.log(JSON.stringify(output));
'''
def cases():
    rand=random.Random(456024)
    for w,h in ((1440,872),(1280,697),(1024,681),(768,956),(1920,936),
                (2560,930),(3440,1392),(3840,2064),(1152,656),(1440,2420)):
        for i in range(64):
            items={key:(width+rand.randint(-57,74),height+rand.randint(-32,66))
                    for key,(width,height) in zip(NAMES,SIZES) if rand.random()<.87}
            if i%8==0:items=dict(zip(NAMES,SIZES))
            saved={}
            for key in rand.sample(list(items),k=i%(len(items)+1)):
                def coordinate():
                    return rand.choice([.5,0,1,.25,.75,rand.uniform(-.4,1.4),rand.random()])
                saved[key]=dict(monitor=0,connector="eDP-1",x=coordinate(),y=coordinate())
            yield dict(width=w,height=h,items=items,saved=saved)

if __name__=='__main__':
    tests=list(cases())
    response=subprocess.run(['node','--input-type=module','-e',PROBE],cwd=BASE,
        input=json.dumps(tests),capture_output=True,text=True,check=True)
    output=json.loads(response.stdout)
    errors=[]
    for index,t in enumerate(tests):
        answer={k:list(v) for k,v in model(**t).items()}
        if answer!=output[index]:errors.append(dict(index=index,test=t,shell=output[index],preview=answer))
    print(f'{len(tests)} equal geometry inputs. {len(errors)} differences.')
    if errors:
        print(json.dumps(errors[0]))
        sys.exit(1)
