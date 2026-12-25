import GLib from 'gi://GLib';
import {now} from './devices.js';

// Capture the real stage. The timestamps bound each screenshot operation.
// get_monotonic_time is shared with GTK. These are observations, not
// generated in-betweens, and not a substitute for performance samples.
export async function capture(ctx,name,region,duration,actions=[],observe=null,interval=20) {
    const start=now();
    const rows=[],input=[],frames=[];
    const t=()=>Math.round((now()-start)/10)/100;
    let i=0;
    const hook=global.stage.connect('after-paint',()=>frames.push({time:t(),...(observe?.()??{})}));
    const timers=new Set();
    for(const [delay,label,action] of actions) {
        const id=GLib.timeout_add(GLib.PRIORITY_DEFAULT,delay,()=>{
            timers.delete(id);
            input.push({time:t(),label});
            action();
            return GLib.SOURCE_REMOVE;
        });
        timers.add(id);
    }
    try {
        while(t()<=duration) {
            const before=t();
            const file=name+'-'+String(i++).padStart(3,'0');
            const state=observe?.();
            await ctx.shot(file,region);
            rows.push({before,after:t(),file,state});
            const wait=interval-(t()-before);
            if(wait>1) await ctx.pause(Math.round(wait));
        }
    } finally {
        for(const id of timers) GLib.source_remove(id);
        global.stage.disconnect(hook);
        ctx.save(name+'-trace',{region,start:start/1000,rows,frames,input});
    }
    return rows;
}
