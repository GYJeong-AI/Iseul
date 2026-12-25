// Only the child in this private lab exercises alternative capture strategies.
import GLib from 'gi://GLib';
import {launch} from './studio.js';
import {normal,devices} from './devices.js';
import {refresh} from './refresh.js';
export async function exercise(ctx){
    const io=devices(ctx);
    try{
        await io.move(1370,700,380);
        await normal(ctx);
        const hz=await refresh(ctx);
        ctx.s.set_string('ui-language','ko');
        await ctx.pause(490);
        const dir=GLib.get_user_data_dir()+'/gnome-shell/extensions/'+ctx.uuid;
        const p=launch(ctx,['/usr/bin/python3','-B',GLib.getenv('DWN_SOURCE')+'/tests/page_cost.py',dir],'page-cost.log');
        await new Promise(resolve=>p.wait_async(null,resolve));
        ctx.check(p.get_successful(),'page strategy comparison');
        const res=JSON.parse(new TextDecoder().decode(GLib.file_get_contents(ctx.dest+'page-cost.json')[1]));
        ctx.check(Math.abs(hz-res.hz)<.5,'GTK and Shell use same rate');
        ctx.check(res.visits.length===res.pages.length*8,'four visits per method and page');
        ctx.check(res.visits.every(r=>r.started&&r.released&&r.frames.length>1),'real page fades completed');
    }finally{io.close();}
}
