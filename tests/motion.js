/* Real GNOME motion comparison, no video during the separate timing suite. */
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {normal,devices,now} from './devices.js';
import {fixture} from './window.js';
import {record} from './recording.js';

export async function exercise(ctx) {
    const {check,until,s,ids,ext,legacy,pause,rect,shot,save}=ctx;
    const io=devices(ctx);
    await io.move(410,480,140);
    await io.move(208,526,490);
    await normal(ctx);
    for(const id of ids)s.set_boolean(id+'-visible',false);
    for(const id of ['cpu','ram','gpu','vram'])s.set_boolean('topbar-show-'+id,true);
    s.set_boolean('topbar-show-codex',false);
    s.set_string('theme-style','liquid');
    s.set_string('glass-quality','balanced');
    s.set_string('theme-color-mode','light');
    if(!legacy)s.set_strv('linked-appearance',[]);
    for(const id of ['topbar','dock']){
        s.set_int(id+'-glass-radius',id==='topbar'?18:24);
        s.set_int(id+'-glass-blur',24);
        // v41 uses a fixed refraction factor, it has no per-surface key.
        if(!legacy)s.set_int(id+'-glass-refraction',65);
        s.set_double(id+'-glass-tint',.15);
    }
    const settings=new Gio.Settings({schema_id:'org.gnome.shell.extensions.dash-to-dock'});
    const wp=legacy?ext._wallpaper:ext.wallpaper;
    ctx.setWallpaper('stripes.png');
    await pause(500);
    const dock=()=>[...(legacy?ext._chrome.dock:ext.dock).entries.values()][0];
    const entry=await until(()=>dock()?.native?._slider?.slide_x>.98&&dock(),'native dock');
    const native=entry.native,slider=native._slider;
    const panel=legacy?ext._chrome.topbar:ext.panel.segments.at(-1);
    await until(()=>wp._renderer?.frameCount && !wp._job,'stripes ready');
    await pause(980);
    const monitor=Main.layoutManager.primaryMonitor;
    const result={legacy,output:[monitor.width,monitor.height],panel:rect(panel.surface.actor),
        dock:rect(entry.surface.actor),period:32,requests:[],slides:[]};
    await shot('wallpaper');
    const f=await fixture(ctx,704,392);
    f.win.move_frame(true,monitor.width-645,0);
    await pause(425);
    const base=f.win.get_frame_rect(),[,y]=f.actor.get_transformed_position();
    f.actor.translation_y=-y-8;
    let active=true;
    const position=delta=>f.win.move_frame(true,Math.round(monitor.width-645+delta),base.y);
    position(0);
    await pause(570);
    await shot('under-panel');
    let phase='hold';
    const sample=()=>({phase,window:active?rect(f.actor):null,panel:rect(panel.surface.actor),
        dock:rect(entry.surface.actor),slide:slider.slide_x,
        ...(GLib.getenv('DWN_DETAIL')?{
            background:rect(entry.background),backdrop:rect(entry.backdrop),dash:rect(entry.dash),
            face:entry.surface.face?rect(entry.surface.face):null,
            clip:entry.surface.clip?rect(entry.surface.clip):null,
            viewport:entry.surface.view?rect(entry.surface.view.actor):null,
            shader:entry.surface.mask?.cache?Object.fromEntries(entry.surface.mask.cache):null,
            slider:rect(slider),inside:rect(slider.child),native:rect(native),
            icons:entry.dash.getAppIcons().map(icon=>rect(icon)),
        }:{})});
    result.initial=sample();
    const glide=(ms)=>new Promise(resolve=>{
        const start=now();
        GLib.timeout_add(0,16,()=>{
            const elapsed=(now()-start)/1000;
            const p=Math.min(1,elapsed/ms);
            const offset=64*Math.sin(p*Math.PI*4);
            position(offset);
            result.requests.push([now()/1000,Math.round(offset)]);
            if(p>=1){resolve();return GLib.SOURCE_REMOVE;}
            return GLib.SOURCE_CONTINUE;
        });
    });
    try{
        await record(ctx,async mark=>{
            const begin=key=>{phase=key;mark(key,sample());};
            begin('window-still');
            await pause(460);
            begin('window-move');
            await glide(2320);
            begin('window-land');
            await pause(650);
            begin('remove-window');
            active=false;
            await f.close();
            await pause(355);
            begin('dock-static');
            await pause(410);
            settings.set_boolean('dock-fixed',false);
            settings.set_boolean('autohide',true);
            await pause(690);
            for(let cycle=0;cycle<3;cycle++){
                for(const target of [1,0]){
                    begin(target?'dock-show':'dock-hide');
                    if(target)native._show();else native._hide();
                    const untilTime=now()+600000;
                    while(now()<untilTime) {
                        result.slides.push([now()/1e3,slider.slide_x,...rect(entry.surface.actor)]);
                        await pause(14);
                    }
                }
            }
            begin('dock-restore');
            settings.set_boolean('dock-fixed',true);
            settings.set_boolean('autohide',false);
            await pause(365);
            begin('dock-rest');
        },sample);
        check(result.requests.length>65,'two complete window cycles');
        for(const [a,b] of [[0,.05],[.05,.95],[.95,1.001]])
            check(result.slides.some(x=>x[1]>=a&&x[1]<b),'dock fraction '+a);
        await until(()=>slider.slide_x>.98,'dock restored');
        check(global.window_group.mapped&&!Main.overview.visible,'normal workspace');
        await shot('rest');
    }finally{
        if(active)await f.close();
        save('motion',result);
        io.close();
    }
}
