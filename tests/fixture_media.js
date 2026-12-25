// Inspect the real private clients separately from any banner or OSD.
import GLib from 'gi://GLib';
import {fixture} from './window.js';
import {normal} from './devices.js';

export async function exercise(ctx) {
    if(GLib.get_home_dir()!==ctx.dir+'/user')throw Error('Separate lab required');
    await normal(ctx);
    const elapsed=()=>GLib.get_real_time()/1000;
    const timeline=[];
    for (const mode of ['movie','browser']) {
        const stamp=event=>{
            timeline.push({mode,event,ms:elapsed()});
            console.log('Fixture',mode,event);
        };
        stamp('open');
        const client=await fixture(ctx,826,418,mode);
        stamp('mapped');
        try {
            client.position(307,9);
            await ctx.until(()=>{
                const name=client.win.get_title();
                return mode==='movie'?name?.startsWith('Frame '):name==='Local WebKit';
            },'ready '+mode,14000);
            const first=client.win.get_title();
            stamp('show');
            await ctx.pause(1120);
            if(mode==='movie'){
                const last=client.win.get_title();
                ctx.check(parseInt(last.slice(6))>parseInt(first.slice(6)),'advancing video time');
            }
        } finally {
            stamp('close');
            await client.close();
            stamp('closed');
            ctx.save('fixture-life',timeline);
        }
    }
}
