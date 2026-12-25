import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {launch} from './studio.js';
import {devices,normal} from './devices.js';
export async function exercise(ctx){
    const {s,ext,check,dir,uuid,dest,shot,pause,rect,save}=ctx;
    const io=devices(ctx);
    await io.move(411,478,158);await io.move(455,524,330);
    await normal(ctx);
    s.set_string('ui-language','ko');
    await pause(300);
    const native=new Gio.Settings({schema_id:'org.gnome.shell.extensions.dash-to-dock'});
    const root=GLib.get_user_data_dir()+'/gnome-shell/extensions/'+uuid;
    const child=launch(ctx,['/usr/bin/python3','-B',GLib.getenv('DWN_SOURCE')+'/tests/dock_probe.py',root]);
    let stopped=false;
    child.wait_async(null,(p,r)=>{p.wait_finish(r);stopped=true;});
    const flag=dir+'/dock-mark';
    const start=GLib.get_monotonic_time(),details=[];
    while(!stopped && GLib.get_monotonic_time()-start<76e6) {
        if(GLib.file_test(flag,GLib.FileTest.EXISTS)){
            const text=new TextDecoder().decode(GLib.file_get_contents(flag)[1]);
            const result=/^set-(bottom|right|left|top)(\d+)$/.exec(text);
            if(result){
                native.set_string('dock-position',result[1].toUpperCase());
                native.set_int('dash-max-icon-size',Number(result[2]));
                native.set_boolean('dock-fixed',result[1]!=='left');
                native.set_boolean('autohide',result[1]==='left');
                native.set_boolean('show-trash',result[1]!=='top');
                native.set_boolean('show-show-apps-button',result[1]!=='right');
                await pause(490);
            }else if (text==='point'){
                const state=JSON.parse(new TextDecoder().decode(GLib.file_get_contents(dest+'dock-settings.json')[1]));
                const [x,y]=state.rows.at(-1).point;
                const win=global.get_window_actors().find(a=>a.mapped&&
                    a.get_meta_window().get_pid()===Number(child.get_identifier()));
                check(!!win,'GTK client mapped on '+state.rows.at(-1).side);
                const [left,top]=rect(win);
                await io.click([Math.round(left+x),Math.round(top+y)]);
            }else{
                if(!/^(dock|home)-[a-z]+[0-9]*$/.test(text))throw Error('Invalid checkpoint');
                await pause(200);
                const all=[...ext.dock.entries.values()];
                const dock=all[0];
                details.push({tag:text,count:all.length,axis:dock?.material?.slideAxis,
                    background:dock?rect(dock.background):[],iconSize:dock?.dash?.iconSize});
                save('dock-entries',details);
                await shot(text);
            }
            GLib.unlink(flag);
        }
        await pause(42);
    }
    if(!stopped)child.force_exit();
    check(stopped && child.get_successful(),'independent native dock profile');
    const result=JSON.parse(new TextDecoder().decode(GLib.file_get_contents(dest+'dock-settings.json')[1]));
    check(result.rows.length===5 && result.checks.length>=25 && result.layouts===320,'all settings and geometry checks completed');
    check(details.length===7 && details.every(r=>r.count===1),'one native instance across rebuilds');
    check(details.every(r=>r.axis===(/left|right/.test(r.tag)?'x':'y')),'correct orientation');
    io.close();
}
