// Diagnostic isolation only. Never use bypassed samples as product timings.
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {addControls} from './controls.js';
import {devices,now} from './devices.js';
import {showLevel} from './osd_scene.js';
import {fixture} from './window.js';
export {exercise} from './performance.js';

export async function profile(ctx,measure) {
    const {ext,s,check,save,pause,until,rect}=ctx;
    const osd=Main.osdWindowManager._osdWindows[Main.layoutManager.primaryIndex];
    const get=()=>ext.panel.polish.cards.get(osd._hbox).surface;
    const obs={},a=addControls(ctx),io=devices(ctx);
    const row=async (label,n,work)=>{
        const probe={times:[],parts:[],bypass:n===1||n===2};
        global._dwnProbe=probe;
        const key=label+'-'+n;
        const run=await measure(key,3900,work);
        // An OSD can keep painting between the last sample and the first
        // slider drag. Detach before dismissal, so later saves cannot grow
        // this interval's arrays without updating its counts or duration.
        delete global._dwnProbe;
        obs[key]={cpu:run.cpu,paint:run.paint.length,calls:probe.times.length,us:probe.times,parts:probe.parts,
            directCPU:probe.times.reduce((acc,t)=>acc+t,0)/10000/run.secs,scene:get()?.source};
        save('probe',obs);
        if(!probe.bypass)check(probe.times.length>100,'hook counted '+key);
    };
    try {
        s.set_string('theme-color-mode','dark');
        s.set_boolean('safe-backdrop',false);
        const tile=await fixture(ctx,809,384);
        tile.position(315,584);
        await pause(780);
        showLevel(osd,.61);
        await pause(220);
        for(const n of [0,1,2,3]){
            let last=-1;
            await row('level',n,t=>{
                const step=Math.trunc(t/100);
                if(step===last)return false;
                last=step;
                showLevel(osd,.5+.36*Math.sin(step*.32));
                return true;
            });
        }
        osd.cancel();
        await until(()=>!osd.mapped,'OSD dismissed');
        await tile.close();
        a.menu.open(true);
        await pause(590);
        const [x,y,w,h]=rect(a.volume.slider);
        const move=t=>[Math.round(x+w*(.5-.27*Math.cos(t/233))),Math.round(y+h/2)];
        await io.move(...move(0),350);
        io.button(true);
        await pause(420);
        for(const n of [0,1,2,3])await row('drag',n,t=>io.pointer.notify_absolute_motion(now(),...move(t)));
        io.button(false);
        await pause(420);
    } finally {
        delete global._dwnProbe;
        io.close();
        a.menu.close(false);
        a.destroy();
        osd.cancel();
    }
}
