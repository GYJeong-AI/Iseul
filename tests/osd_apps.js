// Use actual GTK settings, a WebKit view loading only local content and GTK's
// video backend in a private compositor. Check window identity and lifetime.
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {launch} from './studio.js';
import {normal,devices} from './devices.js';
import {fixture} from './window.js';
import {showLevel} from './osd_scene.js';

export async function exercise(ctx) {
    const {uuid,dir,pause,rect,check,until,shot,save,ext,s}=ctx;
    if(GLib.get_home_dir()!==dir+'/user')throw Error('lab only');
    const osd=Main.osdWindowManager._osdWindows[Main.layoutManager.primaryIndex];
    const plate=()=>ext.panel.polish.cards.get(osd._hbox).surface;
    const scene=!ctx.reference;
    const io=devices(ctx);
    const m=Main.layoutManager.primaryMonitor;
    await io.move(224,210,260);
    await normal(ctx);
    s.set_string('theme-color-mode','dark');
    const rows=[];
    const examine=async (actor,tag)=>{
        const [x,y,w,h]=rect(actor);
        const ox=actor.translation_x,oy=actor.translation_y;
        actor.set_translation(ox+Math.round(m.x+(m.width-w)/2-x),oy+Math.round(m.y+m.height-y-h+12),0);
        await pause(345);
        await shot(tag+'-raw');
        const initial=actor.get_meta_window().get_title();
        showLevel(osd,.41);
        await pause(405);
        const reading={name:tag,level:osd._level.value,box:rect(osd._hbox),window:rect(actor),
            visible:osd.mapped,view:plate().source,inside:!!plate().view?.sources?.has(actor)};
        rows.push(reading);
        save('apps',rows);
        check(osd.mapped&&(!scene||reading.inside),'visible client behind '+tag);
        await shot(tag);
        if(tag==='movie'){
            const time=()=>parseInt(actor.get_meta_window().get_title()?.split(' ')[1]??0,10);
            const frame=time();
            showLevel(osd,.65,true);
            await pause(470);
            const next=time();
            check(frame!==next&&frame>0&&next>0&&initial.startsWith('Frame '),'decoder playing');
            reading.pts=[frame,next];
            save('apps',rows);
            await shot('movie-next');
        }
        osd.cancel();
        await until(()=>!osd.mapped&&!plate().view,'resources released '+tag);
        actor.set_translation(ox,oy,0);
    };
    const root=GLib.get_user_data_dir()+'/gnome-shell/extensions/'+uuid;
    const task=launch(ctx,['/usr/bin/python3','-B',root+'/studio/main.py','--page=appearance']);
    const win=await until(()=>global.get_window_actors().find(a=>a.mapped&&
        a.get_meta_window().get_pid()===Number(task.get_identifier())),'settings',14000);
    await pause(980);
    await examine(win,'settings');
    win.get_meta_window().delete(global.display.get_current_time_roundtrip?.()||Math.floor(GLib.get_monotonic_time()/1000)>>>0);
    await new Promise(done=>task.wait_async(null,done));
    check(task.get_successful(),'settings closed');
    for(const mode of ['movie','browser']) {
        const f=await fixture(ctx,862,548,mode);
        try {
            await until(()=>mode==='browser'?f.win.get_title()==='Local WebKit':
                f.win.get_title()?.startsWith('Frame '),'working '+mode,14000);
            await pause(500);
            await examine(f.actor,mode);
            if(mode==='browser'){
                f.win.move_frame(true,m.x+265,m.y+m.height-483);
                await pause(370);
                const r=f.win.get_frame_rect();
                const widths=new Set();
                for(let i=0;i<=28;i++){
                    if(i%4===0)showLevel(osd,.2+i/45);
                    f.win.move_resize_frame(true,r.x+i,r.y-i,r.width+5*i,r.height-i);
                    await pause(42);
                    widths.add(f.win.get_frame_rect().width);
                    if(i>3 && scene)check(plate().view?.sources?.has(f.actor),'browser resize '+i);
                }
                check(widths.size>3,'client reallocated while OSD visible');
                await shot('resize');
                osd.cancel();
                await until(()=>!osd.mapped&&!plate().view,'released resize');
            }
        } finally {await f.close();}
    }
    io.close();
}
