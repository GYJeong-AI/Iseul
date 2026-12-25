// Capture only the test client's initial Wayland negotiation and state.
import GLib from 'gi://GLib';
import {launch} from './studio.js';
const now=()=>GLib.get_monotonic_time()/1000;
export async function exercise(ctx,kinds=null){
    const {uuid,check,save,pause,shot,until,rect}=ctx;
    const root=GLib.get_user_data_dir()+'/gnome-shell/extensions/'+uuid;
    const rows=[];
    const names=kinds??(GLib.getenv('DWN_DETAIL')?['control','slow']:['studio','studio']);
    for(const [i,name] of names.entries()){
        const row={name,events:[],start:now()};
        rows.push(row);
        const stamp=(tag,extra={})=>row.events.push({tag,time:now(),utc:GLib.get_real_time()/1e3,...extra});
        let stopped=false,win;
        const child=launch(ctx,['/usr/bin/env','WAYLAND_DEBUG=client','/usr/bin/python3','-B',
            GLib.getenv('DWN_SOURCE')+'/tests/configure.py',root,name],'window-'+i+'.log');
        const pid=Number(child.get_identifier());
        child.wait_async(null,(p,r)=>{p.wait_finish(r);stopped=true;});
        const tracker=global.display.connect('window-created',(_,w)=>{
            if(w.get_pid()!==pid)return;
            const state=()=>({suspend:w.suspend_state,focused:w.appears_focused});
            stamp('created',state());
            for(const field of ['suspend-state','appears-focused']){
                w.connect('notify::'+field,()=>stamp(field,state()));
            }
            w.connect('shown',()=>stamp('shown',state()));
            w.connect('unmanaged',()=>stamp('gone'));
        });
        try{
            win=await until(()=>stopped||global.get_window_actors().find(a=>a.mapped&&
                a.get_meta_window()?.get_pid()===pid&&a.get_paint_opacity()>0),'show '+i,19000);
            check(!stopped,'window visible '+i);
            stamp('mapped',{rect:rect(win)});
            await pause(kinds?4250:775);
            await shot('map-'+i);
            win.get_meta_window().delete(global.display.get_current_time_roundtrip()||1);
            await until(()=>stopped,'close',4300);
            check(child.get_successful(),'clean exit');
            await pause(360);
        }finally{
            if(!stopped)child.force_exit();
            global.display.disconnect(tracker);
            save('configure',rows);
        }
    }
}
