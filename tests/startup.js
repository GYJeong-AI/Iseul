import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {meta} from './performance.js';
import {launch} from './studio.js';
import {devices,normal} from './devices.js';

const now=()=>GLib.get_monotonic_time()/1000;
export async function exercise(ctx) {
    const {legacy,uuid,check,shot,save,s,pause,until,rect}=ctx;
    const root=GLib.get_user_data_dir()+'/gnome-shell/extensions/'+uuid;
    const argv=legacy?['gjs','-m',root+'/app/main.js']:
        ['/usr/bin/python3','-B',root+'/studio/main.py'];
    const io=devices(ctx);
    await io.move(425,410,130);
    await io.move(110,520,490);
    await normal(ctx);
    if(GLib.getenv('DWN_DETAIL'))argv.push(legacy?'--page=widgets':'--page=home');
    if(!legacy)s.set_string('ui-language','ko');
    const results=[];
    await pause(640);
    try{
        for(let i=0;i<3;i++){
            await normal(ctx);
            check(!Main.overview.visible&&global.window_group.mapped,'desktop visible before '+i);
            const run={iteration:i,first:i===0};
            const start=now();
            const child=launch(ctx,argv,'studio-'+i+'.log');
            const pid=Number(child.get_identifier());
            let stopped=false,actor=null;
            child.wait_async(null,(p,r)=>{p.wait_finish(r);stopped=true;});
            const paint=global.stage.connect('after-paint',()=>{
                if(!actor) actor=global.get_window_actors().find(a=>a.mapped&&
                    a.get_meta_window()?.get_pid()===pid);
                if(actor?.mapped&&actor.get_paint_opacity()>0&&actor.width>32&&actor.height>32&&
                    run.milliseconds===undefined) {
                    run.milliseconds=now()-start;
                    run.map=meta(pid);
                }
            });
            let checkpoint=4e3;
            const debug=[];
            try{
                await until(()=>{
                    const elapsed=now()-start;
                    if(!stopped&&run.milliseconds===undefined&&elapsed>checkpoint) {
                        checkpoint+=4e3;
                        debug.push({elapsed,pid,meta:meta(pid,true),overview:Main.overview.visible,
                            group:global.window_group.mapped,focus:global.display.focus_window?.get_pid(),
                            clients:global.get_window_actors().map(a=>[a.get_meta_window()?.get_pid(),
                                a.get_meta_window()?.get_gtk_application_id(),a.mapped,a.get_paint_opacity(),rect(a),
                                a.visible,a.get_parent()?.mapped,a.get_meta_window()?.showing_on_its_workspace(),
                                a.get_meta_window()?.minimized,a.get_meta_window()?.get_workspace()?.index()])});
                        save('waiting-'+i,debug);
                    }
                    return stopped||run.milliseconds!==undefined;
                },'first nontransparent paint',16000);
            }catch(error){
                await shot('startup-timeout');
                throw error;
            }finally{global.stage.disconnect(paint);}
            check(!stopped&&!!actor,'window opened '+i);
            const win=actor.get_meta_window();
            await pause(1480);
            run.focus=global.display.focus_window===win;
            run.geometry=rect(actor);
            const box=win.get_frame_rect();
            run.client=[box.x,box.y,box.width,box.height];
            run.app=win.get_gtk_application_id();
            check(run.focus&&box.width>=480&&box.height>=360,'active and visible '+i);
            run.ready=meta(pid,true);
            const idle=now();
            await pause(2100);
            run.idle=meta(pid,true);
            run.seconds=(now()-idle)/1e3;
            run.idleCpu=100*((run.idle.ticks+run.idle.children)-(run.ready.ticks+run.ready.children))/run.seconds;
            results.push(run);
            save('startup',{legacy,results});
            if(i===0)await shot('manager');
            win.delete(global.display.get_current_time_roundtrip?.() || (Math.floor(GLib.get_monotonic_time()/1000)>>>0) || 1);
            await until(()=>stopped,'window closed',7000);
            check(child.get_successful(),'clean shutdown '+i);
            await pause(630);
        }
    }finally{io.close();}
}
