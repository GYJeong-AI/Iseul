// Measure without screenshots, polling the display or forcing idle redrawing.
// Child accounting includes reaped processes (e.g. nvidia-smi in v41) and
// the currently running engine and media decoder at both boundaries.
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {fixture} from './window.js';
import {devices,normal} from './devices.js';
import {refresh} from './refresh.js';

const now=()=>GLib.get_monotonic_time()/1e3;
const hz=Number(GLib.getenv('DWN_HZ'));
const utf8=new TextDecoder();
function read(path) {
    try { return utf8.decode(GLib.file_get_contents(path)[1]); }
    catch { return ''; }
}
export function meta(pid,memory=false) {
    const stat=read('/proc/'+pid+'/stat');
    if(!stat) return null;
    const data=stat.slice(stat.lastIndexOf(')')+2).trim().split(/\s+/);
    const ticks=(Number(data[11])+Number(data[12]))/hz,children=(Number(data[13])+Number(data[14]))/hz;
    const result={ticks,children};
    if(memory) {
        const counters=read('/proc/'+pid+'/smaps_rollup');
        const count=key=>Number(counters.match(new RegExp('^'+key+':\\s+(\\d+)','m'))?.[1]??0);
        result.rss=count('Rss');
        result.pss=count('Pss');
        result.private=count('Private_Clean')+count('Private_Dirty');
        result.threads=Number(data[17]);
    }
    return result;
}
function usage(ctx,wp,memory=false) {
    const engine=ctx.ext.board?.context?.engine;
    const names={shell:'self',engine:(engine?.system??engine)?.pipe?.process?.get_identifier(),
        graphics:engine?.graphics?.pipe?.process?.get_identifier(),decoder:wp?._job?.process?.get_identifier(),
        terminal:ctx.ext.terminal?.child?.get_identifier?.()};
    const all={};
    let ticks=0,pss=0,rss=0,privateKb=0;
    for(const [name,pid] of Object.entries(names)) {
        if(!pid) continue;
        const info=meta(pid,memory);
        if(!info) continue;
        ticks+=info.ticks+info.children;
        if(memory) {
            pss+=info.pss;
            rss+=info.rss;
            privateKb+=info.private;
        }
        all[name]=info;
    }
    return {all,ticks,pss,rss,privateKb};
}
export async function exercise(ctx) {
    const {legacy,ext,check,save,until,pause,s,ids}=ctx;
    const io=devices(ctx);
    await io.move(430,520,120);
    await io.move(430,530,550);
    await normal(ctx);
    const linux=new Gio.Settings({schema_id:'org.gnome.shell.extensions.dash-to-dock'});
    const dock=()=>[...(legacy?ext._chrome.dock:ext.dock).entries.values()][0];
    const wp=legacy?ext._wallpaper:ext.wallpaper;
    const traces=[];
    const machine={legacy,hz,geometry:ctx.rect(global.stage),description:'Wayland virtual display, no capture during timing'};
    const testHz=Number(GLib.getenv('DWN_MONITOR').split('@')[1]||60);
    if(!legacy) machine.refresh=await refresh(ctx);
    // Constant frequency virtual input slightly above the selected output
    // rate. Do not make a stage animation that forces paints on idle scenes.
    machine.inputMs=Math.max(1,Math.floor(1000/testHz));
    const features=(shown,metrics)=>{
        for(const id of ids) s.set_boolean(id+'-visible',shown);
        for(const key of ['cpu','gpu','vram','ram']) s.set_boolean('topbar-show-'+key,metrics);
    };
    const measure=async(name,duration,action=null,framePosition=null)=>{
        const frames=[],paint=[],overhead=[],requests=[],positions=[];
        const memory=usage(ctx,wp,true);
        const startCPU=usage(ctx,wp);
        const count=wp._renderer?.frameCount??0;
        const t0=now();
        let before=0,pending=null;
        const start=global.stage.connect('before-paint',()=>{before=now();});
        const end=global.stage.connect('after-paint',()=>{
            const at=now();
            frames.push(at-t0);
            if(framePosition) positions.push(framePosition());
            if(before>0) paint.push(at-before);
            if(pending!==null) { overhead.push(at-pending);pending=null; }
        });
        const tick=action && GLib.timeout_add(0,machine.inputMs,()=>{
            const at=now();
            if(action(at-t0)!==false) {
                requests.push(at-t0);
                if(pending===null) pending=at;
            }
            return GLib.SOURCE_CONTINUE;
        });
        await pause(duration);
        if(tick) GLib.source_remove(tick);
        global.stage.disconnect(start);
        global.stage.disconnect(end);
        const secs=(now()-t0)/1e3;
        const after=usage(ctx,wp);
        const cpu=(after.ticks-startCPU.ticks)*100/secs;
        const main=(after.all.shell.ticks-startCPU.all.shell.ticks)*100/secs;
        const decoded=(wp._renderer?.frameCount??0)-count;
        const row={name,t0,secs,cpu,main,memory,endMemory:usage(ctx,wp,true),decoded,frames,paint,requests,overhead,positions,
            begin:startCPU.all,finish:after.all};
        traces.push(row);
        save('perf',{machine,traces});
        check(cpu>=0 && cpu<10000,'valid CPU accounting '+name);
        if(action) check(frames.length>5,'movement repaints '+name);
        await pause(210);
        return row;
    };
    if(['populated','video_cost','playback','prism_perf','lens_cost','banner_cost','popup_cost'].includes(ctx.scenario)){
        const {profile}=await import('./'+ctx.scenario+'.js');
        try{await profile(ctx,measure);}finally{io.close();}
        return;
    }
    const observe=async ms=>{
        await until(()=>wp._renderer?.frameCount && !wp._job,'wallpaper decoded');
        await pause(ms);
    };
    // Equal controls, output and source interval, no personal integrations.
    s.set_string('glass-quality','balanced');
    for(const key of ['topbar','dock',...ids]) {
        s.set_int(key+'-glass-radius',24);
        s.set_int(key+'-glass-blur',24);
        s.set_double(key+'-glass-tint',.16);
    }
    if(!legacy) {
        s.set_strv('linked-appearance',[]);
        s.set_int('panel-refresh-seconds',2);
    }
    s.set_int('storage-refresh-seconds',1);
    s.set_int('network-refresh-seconds',1);
    features(true,true);
    if (ctx.scenario==='idle') {
        // Keep the normal workload, discard startup. At 100 clock ticks/s a
        // few extra ticks can dominate the short interactive suite's idle row.
        try {
            await observe(8500);
            for(let i=0;i<3;i++)
                await measure('idle-'+i,15000);
        } finally {
            io.close();
        }
        return;
    }
    await observe(1300);
    await measure('all-idle',6050);
    s.set_string('theme-style','classic');
    await pause(950);
    await measure('classic-idle',6050);
    s.set_string('theme-style','liquid');
    features(false,false);
    s.set_boolean('topbar-visible',false);
    s.set_boolean('dock-visible',false);
    await pause(910);
    await measure('wallpaper-only',3200);
    for(const id of ids) s.set_boolean(id+'-visible',true);
    await pause(810);
    await measure('widgets-only',4200);
    s.set_boolean('topbar-visible',true);
    s.set_boolean('dock-visible',true);
    features(false,true);
    await pause(1300);
    await measure('chrome-idle',6100);
    features(true,true);
    ctx.setWallpaper('stripes.png');
    await pause(690);
    await observe(660);
    const entry=await until(()=>dock()?.native?._slider?.slide_x>.98 && dock(),'dock loaded');
    const native=entry.native;
    const f=await fixture(ctx,660,392);
    const out=Main.layoutManager.primaryMonitor;
    const x0=out.width-700;
    f.win.move_frame(true,x0,0);
    await pause(270);
    const base=f.win.get_frame_rect();
    const [,ay]=f.actor.get_transformed_position();
    f.actor.translation_y=-ay-8;
    const move=t=>f.win.move_frame(true,Math.round(x0-38+135*Math.sin(t*2*Math.PI/940)),base.y);
    move(0);
    await pause(780);
    check(!Main.overview.visible && global.window_group.mapped,'normal workspace');
    await measure('window-still',3150);
    await measure('window-motion',5200,move);
    if(GLib.getenv('DWN_DETAIL')) {
        // Identical visible controls, motion and wallpaper, and identical
        // card origins. Keep each product's own font metrics and heights.
        const outputs=(legacy?ext._manager:ext.board).adapter.getMonitors();
        const monitor=outputs.find(m=>m.primary)??outputs[0];
        const area=monitor.workArea;
        const standard=[[48,64],[390,64],[1050,64],[48,488],[330,488],[610,488]];
        const dense=[[16,52],[352,52],[688,52],[949,52],[949,264],[688,264]];
        const snapshot=()=>Object.fromEntries(ids.map(id=>[id,ctx.rect(ctx.actor(id))]));
        const coordinates={original:snapshot()};
        const place=async (positions,name)=>{
            const anchors=Object.fromEntries(ids.map((id,i)=>{
                const [x,y]=positions[i];
                const [,,w,h]=ctx.rect(ctx.actor(id));
                return [id,{monitor:monitor.index,connector:monitor.connector??'',
                    x:(x-area.x)/(area.width-w),y:(y-area.y)/(area.height-h)}];
            }));
            s.set_string('positions',JSON.stringify(anchors));
            move(0);
            await pause(780);
            const measured=snapshot();
            coordinates[name]=measured;
            save('matched',coordinates);
            for(const [i,id] of ids.entries()) {
                const [x,y]=measured[id];
                check(Math.abs(positions[i][0]-x)<=1 && Math.abs(positions[i][1]-y)<=1,name+' origin '+id);
            }
            await measure(name,5200,move);
        };
        await place(standard,'window-spread');
        await place(dense,'window-dense');
        features(false,true);
        move(0);
        await pause(920);
        await measure('window-no-cards',5200,move);
        s.set_string('positions','{}');
        features(true,true);
        await pause(900);
    }
    await f.close();
    linux.set_boolean('dock-fixed',false);
    linux.set_boolean('autohide',true);
    await pause(960);
    let cycle=-1;
    const slides=[];
    await measure('dock-motion',5600,t=>{
        const n=Math.floor(t/610);
        slides.push(native._slider.slide_x);
        if(n===cycle) return false;
        cycle=n;
        if(n%2===0) native._show(); else native._hide();
        return true;
    },()=>native._slider.slide_x);
    save('slides',slides);
    check(Math.min(...slides)<.05 && Math.max(...slides)>.95 && slides.some(n=>n>.05&&n<.95),'dock slides');
    linux.set_boolean('dock-fixed',true);
    linux.set_boolean('autohide',false);
    await pause(620);
    ctx.setWallpaper('video.webm','live');
    await until(()=>wp._job && wp._renderer?.frameCount>5,'video active',12000);
    await pause(600);
    const row=await measure('live-desktop',6600);
    check(row.decoded>12,'decoder presented frames');
    ctx.setWallpaper('scene.png');
    await pause(520);
    await observe(600);
    io.close();
}
