import GLib from 'gi://GLib';
import {launch} from './studio.js';
import {normal,devices} from './devices.js';
import {refresh} from './refresh.js';
export async function exercise(ctx){
    const {s,check,pause,uuid,dest}=ctx;
    const io=devices(ctx);
    await io.move(482,400,200);await io.move(1370,700,380);await normal(ctx);
    const hz=await refresh(ctx);
    s.set_string('ui-language','ko');
    await pause(420);
    const root=GLib.get_user_data_dir()+'/gnome-shell/extensions/'+uuid;
    const replay=Boolean(GLib.getenv('DWN_NAMES'));
    for(const turn of replay?['initial','reopen']:['initial']){
    const p=launch(ctx,['/usr/bin/python3','-B',GLib.getenv('DWN_SOURCE')+'/tests/studio_rate.py',root,String(GLib.get_monotonic_time())]);
    await new Promise(resolve=>p.wait_async(null,resolve));

    check(p.get_successful(),'real GTK animation workload');
    const res=JSON.parse(new TextDecoder().decode(GLib.file_get_contents(dest+'studio-rate.json')[1]));
    check(!res.errors.length && res.checks.length>14,'navigation, scrolling, controls and cancel');
    check(Math.abs(res.hz-hz)<.5,'GDK and Mutter refresh rates agree');
    if(replay) { ctx.save('studio-rate-'+turn,res);await pause(620); }
    }
    io.close();
}
