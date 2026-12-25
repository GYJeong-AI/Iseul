// The browser is launched only in the offline, disposable Debian guest.
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Clutter from 'gi://Clutter';
import {launchESR,maximize} from './esr.js';
import {devices,normal} from './devices.js';
import {refresh} from './refresh.js';
import {capture} from './capture.js';
import {showLevel} from './osd_scene.js';
import {change} from './firefox_theme.js';

const bms='blur-my-shell@aunetx';
const type=a=>a?GObject.type_name_from_instance(a):'absent';
export async function exercise(ctx) {
    const {s,dir,ext,check,until,save,pause,shot,rect,legacy}=ctx;
    check(GLib.getenv('DWN_PRIVATE_DAEMON') && GLib.getenv('DWN_BLUR')==='1' &&
          GLib.get_home_dir()===dir+'/user' && GLib.file_test(dir+'/user/lab-profile/user.js',GLib.FileTest.IS_REGULAR),
          'fresh private ESR profile, no host bus');
    const schema=Gio.SettingsSchemaSource.new_from_directory(
        GLib.get_user_data_dir()+'/gnome-shell/extensions/'+bms+'/schemas',
        Gio.SettingsSchemaSource.get_default(),false);
    const group=sub=>new Gio.Settings({settings_schema:schema.lookup('org.gnome.shell.extensions.blur-my-shell.'+sub,false)});
    for(const p of ['overview','appfolder','panel','dash-to-dock','screenshot','lockscreen','window-list','popup'])
        group(p).set_boolean('blur',false);
    const app=group('applications');
    for(const [k,v] of Object.entries({'static-blur':false,'enable-all':true,'dynamic-opacity':false,blur:true}))
        app.set_boolean(k,v);
    app.set_int('opacity',220);
    const io=devices(ctx);
    await io.move(461,480,220);
    await io.move(236,720,320);
    await normal(ctx);
    if(!legacy) s.set_string('ui-language','ko');
    if(GLib.getenv('DWN_NAMES')) await change(ctx,'glass');
    const fast=!!GLib.getenv('DWN_ESR_COMMAND');
    if(fast)await refresh(ctx);
    const child=launchESR(ctx,'firefox.log');
    let stopped=false;
    child.wait_async(null,(proc,result)=>{proc.wait_finish(result);stopped=true;});
    const matches=()=>global.get_window_actors().filter(actor=>actor.mapped &&
        /firefox/i.test(actor.get_meta_window().get_wm_class()??''));
    const states=[];
    const dump=()=>save('firefox',{states,legacy,stopped,open:matches().map(a=>[a.get_meta_window().get_wm_class(),
        a.get_meta_window().get_title(),rect(a)])});
    try{
        const actor=await until(()=>stopped||matches().find(a=>a.width>620&&a.height>450),'browser surface',38500);
        check(!stopped,'Firefox started');
        const win=actor.get_meta_window();
        await pause(2500);
        await shot('initial');
        dump();
        check(type(actor)==='MetaWindowActorWayland','native Wayland Firefox');
        const w=Main.layoutManager.primaryMonitor.width;
        win.move_frame(true,w-win.get_frame_rect().width-30,43);
        await pause(780);
        await until(()=>win.get_title()?.includes('Desktop Widgets'),'local page title',11300);
        const panelView=()=>legacy?ext._chrome?.topbar?.surface?._view:ext.panel?.segments.at(-1)?.surface?.view;
        const clones=()=>Array.from(panelView().scene.views,v=>v.sources.get(actor)?.clone).filter(Boolean);
        const read=tag=>{
            const back=panelView();
            const clone=back?.sources?.get(actor);
            const data={tag,window:rect(actor),opacity:actor.opacity,originalBlur:!!win.blur_actor?.mapped,
                children:actor.get_children().map(c=>[type(c),c.name,c.opacity]),drawable:type(clone?.clone?.get_source()),sampled:clones().map(c=>type(c.get_source())),
                cloneOpacity:clone?.clone?.get_source()?.opacity,includesBlur:!!(win.blur_actor&&clone?.clone?.get_source()===actor)};
            states.push(data);
            dump();
            return data;
        };
        const sample=async (tag,blur=true,ms=1300,expected=null)=>{
            await pause(650);
            const entry=read(tag);
            check(entry.originalBlur===blur,'original blur '+tag);
            if(blur) check(entry.children.some(c=>c[2]===220),'Firefox foreground remains translucent '+tag);
            const b=win.get_frame_rect();
            const region=[b.x+b.width-316,Math.max(34,b.y+Math.round(actor.translation_y)),314,192];
            await shot(tag+'-full');
            let wrong=0;
            const verify=expected?()=>{
                const all=clones();
                if(!all.length || all.some(c=>c.get_source()!==expected)) wrong++;
                return {count:all.length};
            }:null;
            const frames=await capture(ctx,tag,region,ms,[],verify,fast?0:20);
            if(expected) check(!wrong,'all paints using only selected source '+tag+' wrong='+wrong);
            check(frames.length>=8,'right corner capture '+tag);
            return entry;
        };
        await sample('plain',false);
        Main.extensionManager.enableExtension(bms);
        await until(()=>Main.extensionManager.lookup(bms)?.state===1,'BMS active');
        await until(()=>win.blur_actor?.mapped,'Firefox blur enabled',10100);
        await sample('dynamic');
        maximize(win,true);
        await pause(680);
        await sample('maximized',true,2650);
        const withLevel=async tag=>{
            if(legacy || !GLib.getenv('DWN_DETAIL'))return;
            const osd=Main.osdWindowManager._osdWindows[Main.layoutManager.primaryIndex];
            const plate=()=>ext.panel.polish.cards.get(osd._hbox)?.surface;
            const fg=actor.get_children().find(c=>type(c)==='MetaSurfaceContainerActorWayland');
            let k=0;
            const tick=()=>{showLevel(osd,.5+.36*Math.sin(++k/4),k>11);return GLib.SOURCE_CONTINUE;};
            tick();
            const id=GLib.timeout_add(0,112,tick);
            try {
                await pause(340);
                if(!ctx.reference) {
                    check(!!fg&&plate().view?.sources.get(actor)?.drawable===fg,tag+' foreground only');
                    await sample(tag,true,2180,fg);
                } else await sample(tag,true,2180);
                check(osd.mapped&&k>=12,tag+' volume and brightness');
            } finally { GLib.source_remove(id);osd.cancel(); }
            await until(()=>!osd.mapped&&!plate().view,'hidden '+tag);
        };
        const withBanner=async tag=>{
            if(legacy||!GLib.getenv('DWN_DETAIL'))return;
            const {privateBanners}=await import('./banner_scene.js');
            const {send,tray,cleanup}=privateBanners(ctx);
            await pause(200);
            try{
                const item=send();
                const card=await until(()=>tray._notification===item&&ext.panel.polish.cards.get(tray._banner),'banner attached');
                const fg=actor.get_children().find(c=>type(c)==='MetaSurfaceContainerActorWayland');
                await pause(397);
                if(!ctx.reference){
                    check(!!fg&&card.surface.view?.sources.get(actor)?.drawable===fg,tag+' foreground only');
                    await sample(tag,true,1330,fg);
                }else await sample(tag,true,1330);
                check(tray._notification===item && tray._banner?.mapped,tag+' native banner still visible');
                tray._expireNotification();
                await until(()=>card.surface._disposed&&!card.surface.view,'no banner view '+tag);
            }finally{cleanup();}
        };
        await withLevel('osd-live');
        await withBanner('banner-live');
        maximize(win,false);
        await pause(680);
        const [,oy]=actor.get_transformed_position();
        const shift=-Math.round(oy)-8;
        actor.translation_y=shift;
        const moved=await sample('under-panel');
        if(!legacy) check(moved.drawable==='MetaSurfaceContainerActorWayland'&&moved.cloneOpacity===220,
            'foreground only, no recursive blur');
        if(fast){
            // Use the compositor clock for the 120 Hz probe. Measure this
            // movement separately, without reading pixels during the sweep.
            const samples=[];
            const start=GLib.get_monotonic_time();
            const fg=actor.get_children().find(c=>type(c)==='MetaSurfaceContainerActorWayland');
            const hook=global.stage.connect('after-paint',()=>{
                const all=clones();
                samples.push([(GLib.get_monotonic_time()-start)/1000,actor.translation_x,
                    all.length,all.every(c=>c.get_source()===fg),!!win.blur_actor?.mapped]);
            });
            const ticker=new Clutter.Timeline({actor,duration:1340});
            ticker.connect('new-frame',(_t,t)=>{
                actor.translation_x=22*Math.sin(Math.PI*4*t/1340);
            });
            try {
                await new Promise(resolve=>{ticker.connect('completed',()=>resolve());ticker.start();});
            } finally {
                global.stage.disconnect(hook);
                ticker.stop();
                actor.translation_x=0;
                save('browser-sweep',samples);
            }
            check(samples.length>5 && samples.some(r=>r[1]>18) && samples.some(r=>r[1]<-18),'complete sweep');
            check(samples.every(r=>r[2] && r[3] && r[4]),'all sweep paints retain foreground only and blur');
        }else{
            for(let i=0;i<80;i++){
                actor.translation_x=Math.round(22*Math.sin(i*Math.PI/20));
                await pause(16);
            }
            actor.translation_x=0;
        }
        await sample('landed');
        // Repeated partial panel damage over a stationary window. Only the
        // left side of the page itself is animated. The right must not change.
        let active=true;
        const source=GLib.timeout_add(0,151,()=>{
            active=!active;
            s.set_boolean('topbar-show-gpu',active);
            return GLib.SOURCE_CONTINUE;
        });
        try {
            await sample('panel-updates',true,3650);
            const childSurface=actor.get_children().find(c=>type(c)==='MetaSurfaceContainerActorWayland');
            const original=clones().map(c=>[c,c.get_source()]);
            check(original.length>0 && childSurface?.opacity===220 && win.blur_actor?.mapped,'controlled sources available');
            try{
                // Change only the read-only proxy's paint source. Keep the
                // same process, blur, client, damage pattern and window position.
                for(const [tag,source] of (legacy?
                    [['a-root',actor],['b-client',childSurface],['c-client',childSurface],['d-root',actor]]:
                    [['a-client',childSurface],['b-root',actor],['c-root',actor],['d-client',childSurface]])){
                    for(const c of clones()) c.set_source(source);
                    await sample(tag,true,2250,source);
                }
            } finally {
                for(const [c,originalSource] of original) if(clones().includes(c)) c.set_source(originalSource);
            }
        }
        finally { GLib.source_remove(source);s.set_boolean('topbar-show-gpu',true); }
        app.set_boolean('static-blur',true);
        await sample('static');
        actor.translation_y=0;
        await sample('restored');
        if(!legacy && GLib.getenv('DWN_DETAIL')) {
            maximize(win,true);
            await pause(940);
            await withLevel('osd-static');
            await withBanner('banner-static');
            maximize(win,false);
            await pause(730);
        }
        app.set_boolean('blur',false);
        await until(()=>!win.blur_actor,'release application blur');
        Main.extensionManager.disableExtension(bms);
        await pause(430);
        check(read('detached').children.every(c=>c[2]===255),'no residual opacity');
        win.delete(global.display.get_current_time_roundtrip?.()||((GLib.get_monotonic_time()/1000)>>>0)||1);
        await until(()=>stopped,'private browser exited',13300);
        check(child.get_successful(),'clean exit');
    } finally {
        dump();
        if(!stopped) child.force_exit();
        io.close();
    }
}
