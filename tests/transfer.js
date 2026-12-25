import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {launch} from './studio.js';

export async function exercise(ctx) {
    const {uuid,s,dir,dest,shot,check,until,pause}=ctx;
    s.set_string('ui-language','ko');
    s.set_int('common-glass-radius',41);
    Main.extensionManager.disableExtension(uuid);
    await until(()=>!Main.extensionManager._extensionOrder.includes(uuid),'Next disabled');
    await pause(600);
    await launchTransfer(ctx);
    check(s.get_int('common-glass-radius')===41,'external process sees restored settings');
    const next=await ctx.enable();
    await until(()=>next.board.entries.size>=6,'widgets reloaded');
    await pause(1280);
    check(next.board.entries.get('calendar').surface.params.corner===41,'restored radius on Shell');
    await shot('reloaded');
}

export async function launchTransfer(ctx,hook=async()=>{}) {
    const {uuid,dir,dest,shot,check,pause}=ctx;
    const root=GLib.get_user_data_dir()+'/gnome-shell/extensions/'+uuid;
    const child=launch(ctx,['/usr/bin/python3','-B',GLib.getenv('DWN_SOURCE')+'/tests/transfer_probe.py',root]);
    let stopped=false;
    child.wait_async(null,(p,r)=>{p.wait_finish(r);stopped=true;});
    const flag=dir+'/transfer-shot';
    const start=GLib.get_monotonic_time();
    while(!stopped&&GLib.get_monotonic_time()-start<55e6){
        if(GLib.file_test(flag,GLib.FileTest.EXISTS)) {
            const key=new TextDecoder().decode(GLib.file_get_contents(flag)[1]);
            if(!/^[a-z-]+$/.test(key))throw new Error('unexpected checkpoint');
            await pause(200);
            await shot(key);
            await hook(key);
            GLib.unlink(flag);
        }
        await pause(32);
    }
    if(!stopped)child.force_exit();
    check(stopped&&child.get_successful(),'transfer application closed cleanly');
    const result=JSON.parse(new TextDecoder().decode(GLib.file_get_contents(dest+'transfer.json')[1]));
    for(const entry of result.checks) check(true,entry);
}
