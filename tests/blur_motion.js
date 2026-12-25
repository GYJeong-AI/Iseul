// Fractional motion of the only Wayland surface tree inside a BMS root.
// Native screenshots for the five held positions, no screenshots in the sweep.
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as MessageTray from 'resource:///org/gnome/shell/ui/messageTray.js';
import {meta} from './performance.js';
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import {privateBanners} from './banner_scene.js';
import {showLevel} from './osd_scene.js';
import {refresh} from './refresh.js';
import {fixture} from './window.js';

export async function probe(ctx,app,bms) {
    const {ext,check,save,until,shot,rect,pause,reference}=ctx;
    const rate=await refresh(ctx);
    const panel=()=>ext.panel.segments.at(-1).surface.view;
    const m=Main.layoutManager.primaryMonitor;
    const f=await fixture(ctx,m.width-24,m.height-8,'tall');
    const {actor,win}=f;
    const repeated=!!GLib.getenv('DWN_NAMES');
    const place=(dx,dy=0)=>f.position(12+dx,-10+dy);
    place(0);
    await pause(380);
    Main.extensionManager.enableExtension(bms);
    await until(()=>Main.extensionManager.lookup(bms)?.state===1,'blur loaded');
    await until(()=>win.blur_actor?.mapped,'blur active');
    const osd=Main.osdWindowManager._osdWindows[Main.layoutManager.primaryIndex];
    const plate=a=>ext.panel.polish.cards.get(a)?.surface;
    const rows=[], sweeps=[], guards=[];
    const dump=()=>save('subpixel',{rate,reference,rows,sweeps,guards});
    for(const mode of ['dynamic','static']){
        if(mode==='static')app.set_boolean('static-blur',true);
        await pause(650);
        const fg=actor.get_children().find(c=>GObject.type_name_from_instance(c)==='MetaSurfaceContainerActorWayland');
        check(fg?.opacity===220&&win.blur_actor?.mapped,mode+' intact client and blur');
        // The test surfaces and the window are ephemeral and non-interactive.
        const {send,tray,cleanup}=privateBanners(ctx);
        let timer=0;
        try{
            const item=repeated?send('Ready for review',MessageTray.Urgency.CRITICAL):send();
            const card=await until(()=>tray._notification===item&&plate(tray._banner),'real banner');
            const update=()=>{showLevel(osd,.59);return GLib.SOURCE_CONTINUE;};
            update();
            timer=GLib.timeout_add(0,112,update);
            await pause(375);
            check(tray._banner.mapped&&osd.mapped,'real OSD and banner mapped');
            const inspect=()=>{
                const views=[panel(),card.view,plate(osd._hbox)?.view];
                const targets=views.map(view=>view?.sources?.get(actor)?.clone);
                const flags=targets.map(clone=>clone?.get_source()===fg);
                const copies=[...views[0].scene.views].map(v=>v.sources.get(actor)?.clone).filter(Boolean);
                const [x,y]=actor.get_transformed_position();
                // The dock uses a padded texture tile and offsets the shader's
                // sampling window. Its clone origin is not a stage coordinate.
                const err=targets.filter(Boolean).map(clone=>{
                    const [cx,cy]=clone.get_transformed_position();
                    return Math.max(Math.abs(cx-x),Math.abs(cy-y));
                });
                return {x,y,flags,err,mapped:[tray._banner?.mapped,osd.mapped,osd._hbox?.mapped],
                    client:copies.every(c=>c.get_source()===fg),count:copies.length,
                    live:!!win.blur_actor?.mapped&&fg.opacity===220,delta:Math.max(0,...err)};
            };
            for(const [idx,dx] of [0,.25,.5,.75,1].entries()){
                place(dx);
                await pause(95);
                const tag=mode+'-'+idx;
                const entry={tag,dx,rect:rect(panel().actor),window:rect(actor),
                    osd:rect(osd._hbox),banner:rect(tray._banner),...inspect()};
                check(entry.window[3]+entry.window[1]-6>=entry.osd[1]+entry.osd[3],
                    'window spans the full OSD '+tag);
                rows.push(entry);
                await shot(tag);
                dump();
            }
            // The single sweep keeps the original capture and urgency. For
            // longer observations keep one real banner resident until the
            // last gesture, with no disk writes while the window is moving.
            const rounds=repeated?Number(GLib.getenv('DWN_ROUNDS')||6):1;
            for(let n=0;n<rounds;n++){
                const list=[];
                const group={mode,list};
                sweeps.push(group);
                const clock=new Clutter.Timeline({actor,duration:845});
                let before=0;
                const stage=repeated?global.stage.connect('before-paint',()=>{
                    before=GLib.get_monotonic_time();
                }):0;
                const cpu=repeated?meta('self').ticks:0;
                const start=GLib.get_monotonic_time();
                const hook=global.stage.connect('after-paint',()=>{
                    const t=GLib.get_monotonic_time();
                    const row={ms:(t-start)/1000,...inspect()};
                    if(repeated){
                        row.paintMs=before?(t-before)/1000:null;
                        row.probeMs=(GLib.get_monotonic_time()-t)/1000;
                    }
                    list.push(row);
                });
                try{
                    clock.connect('new-frame',(_a,t)=>place(6*Math.sin(t*.015),6*Math.sin(t*.012)));
                    await new Promise(resolve=>{clock.connect('completed',resolve);clock.start();});
                }finally{
                    global.stage.disconnect(hook);
                    if(stage){
                        global.stage.disconnect(stage);
                        group.at=start;
                        group.duration=(GLib.get_monotonic_time()-start)/1000;
                        group.shellCpuMs=(meta('self').ticks-cpu)*1000;
                    }
                    clock.stop();
                    place(0);
                }
                check(list.length>10&&list.some(e=>e.x>16)&&list.some(e=>e.x<8),'sweep '+mode);
                check(list.every(e=>e.live && e.client),'no recursive backdrop '+mode);
                check(tray._notification===item&&tray._banner.mapped&&osd.mapped,'both surfaces remain visible '+mode);
                if(repeated&&n+1<rounds)await pause(174);
            }
            dump();
            tray._expireNotification();
            await until(()=>!tray._banner?.mapped,'banner closed');
        }finally{
            if(timer)GLib.source_remove(timer);
            osd.cancel();
            cleanup();
        }
        await pause(400);
        place(.5,.25);
        await pause(160);
        for(const [who,key,bad] of [[actor,'scale_x',.94],[actor,'rotation_angle_z',1],
            [actor,'opacity',207],[fg,'translation_x',4]]){
            const saved=who[key];
            try{
                who[key]=bad;
                await pause(95);
                guards.push({mode,key,rejected:!panel().sources.size,blur:!!win.blur_actor?.mapped});
            }finally{who[key]=saved;}
            await pause(110);
            guards.at(-1).restored=panel().sources.get(actor)?.drawable===fg;
            dump();
        }
        place(0);
    }
    app.set_boolean('blur',false);
    await until(()=>!win.blur_actor,'blur released');
    Main.extensionManager.disableExtension(bms);
    await pause(450);
    await f.close();
    check(rows.every(e=>e.live&&e.client),'all held samples preserve real blur');
    check(guards.every(e=>e.rejected&&e.blur),'unsafe transforms blocked');
    if(!reference){
        for(const row of rows)check(row.flags.every(Boolean)&&row.delta<.01,'three surfaces aligned '+row.tag);
        for(const sweep of sweeps)check(sweep.list.every(e=>e.flags.every(Boolean)&&e.delta<.01),
            'every paint follows client '+sweep.mode);
        check(guards.every(e=>e.restored),'all valid client branches restored');
    }
}
