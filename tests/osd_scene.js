// Real Shell OSD entries, private bus only. No volume or brightness setting writes.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {fixture} from './window.js';
import {normal,devices} from './devices.js';
import {record} from './recording.js';

export function showLevel(osd,value,brightness=false,max=1) {
    osd.setIcon(Gio.ThemedIcon.new(brightness?'display-brightness-symbolic':'audio-volume-medium-symbolic'));
    osd.setLabel(null);
    osd.setMaxLevel(max);
    osd.setLevel(value);
    osd.show();
}

export async function exercise(ctx) {
    const {pause,check,ext,shot,s,save,rect,until}=ctx;
    const io=devices(ctx);
    await io.move(357,430,270);
    await normal(ctx);
    const changed=!ctx.reference;
    s.set_string('theme-color-mode','dark');
    const dockSchema='org.gnome.shell.extensions.dash-to-dock';
    if(Gio.SettingsSchemaSource.get_default().lookup(dockSchema,true))
        new Gio.Settings({schema_id:dockSchema}).set_string('dock-position','RIGHT');
    s.set_strv('linked-appearance',[]);
    s.set_double('topbar-glass-tint',0);
    s.set_int('topbar-glass-blur',24);
    s.set_int('topbar-notification-transparency',0);
    const osds=Main.osdWindowManager._osdWindows;
    const osd=osds[Main.layoutManager.primaryIndex];
    const card=o=>ext.panel.polish.cards.get(o._hbox)?.surface;
    const plate=()=>card(osd);
    const results=[];
    const fades=[];
    const m=Main.layoutManager.primaryMonitor;
    const read=()=>({box:rect(osd._hbox),bar:rect(osd._level),source:plate().source,
        opacity:osd.opacity,level:osd._level.value,clients:plate().view?.sources?.size??0});
    await pause(540);
    // A read between layout passes can include the outer bottom margin in
    // get_transformed_size(). Capture the on-screen box of a painted frame.
    const opening=[];
    const observer=global.stage.connect('after-paint',()=>{
        const t=osd._hbox;
        if(!osd.mapped||!t.has_allocation()||osd.opacity===0)return;
        opening.push({box:rect(t),alpha:osd.opacity,plate:rect(plate().actor)});
    });
    showLevel(osd,.32);
    try {
        await until(()=>opening.at(-1)?.alpha===255,'OSD paint at full opacity',2500);
        await pause(170);
    } finally {global.stage.disconnect(observer);}
    save('opening',{opening,between:{allocated:osd._hbox.has_allocation(),box:rect(osd._hbox)}});
    const [x,y,w,h]=opening.at(-1).box;
    const area=[x-52,y-36,w+104,Math.min(h+72,m.y+m.height-y+36)];
    check(h>0&&y+h<=m.y+m.height,'OSD visible within monitor');
    const pair=async(name,actor=null,brightness=false,enabled=true)=>{
        const start=GLib.get_monotonic_time();
        osd.cancel();
        // In a software compositor the built-in fade can span slow frames.
        // Measure it and wait for actual unmap, with a hard failure on leaks.
        await until(()=>!osd.mapped,'native OSD finished fade '+name,2500);
        fades.push({name,ms:(GLib.get_monotonic_time()-start)/1000,retained:!!plate().view});
        save('fades',fades);
        check(!osd.mapped&&!plate().view,'disposed after fade '+name);
        await shot(name+'-raw',area);
        showLevel(osd,.32,brightness);
        await pause(340);
        const data={name,area,...read(),plate:rect(plate().actor),sampled:!!plate().view?.sources?.has(actor)};
        results.push(data);
        save('osd-scenes',results);
        await shot(name,area);
        if(name==='dark'||name==='moving')await shot(name+'-screen');
        check(data.plate.every((v,i)=>Math.abs(v-data.box[i])<=1),name+' aligned');
        if(changed && enabled) {
            check(data.source==='scene',name+' uses scene');
            if(actor)check(data.sampled,name+' client sampled');
        }
        if(!enabled)check(data.source!=='scene','safe '+name);
    };
    await pair('wall');
    const windows=[];
    const launch=async(mode)=>{
        const f=await fixture(ctx,Math.min(800,m.width-10),330,mode);
        f.position(x-170,y-130);
        windows.push(f);
        await pause(365);
        return f;
    };
    for(const mode of ['light','dark','ocean','lemon']){
        const f=await launch(mode);
        await pair(mode,f.actor,mode==='lemon');
    }
    const f=await launch('');
    const left=x-95;
    f.position(left,y-100);
    await pair('moving',f.actor);
    const stacked=await launch('transparent');
    await pair('layers',stacked.actor);
    await stacked.close(); windows.pop();
    if(GLib.getenv('DWN_CAPTURE')){
        osd.cancel();
        await pause(430);
        await record(ctx,async mark=>{
            mark('volume-open');
            showLevel(osd,.18);
            await pause(300);
            mark('move-start');
            for(let i=0;i<115;i++){
                if(i%6===0)showLevel(osd,.51-.32*Math.cos(i/14));
                f.position(left+i,y-100);
                await pause(17);
            }
            mark('move-end');
            await pause(520);
            mark('exit');
            osd.cancel();
            await pause(370);
            mark('brightness');
            showLevel(osd,.63,true);
            await pause(1790);
            mark('hidden');
        },()=>osd.mapped?read():{opacity:0});
    }
    s.set_boolean('safe-backdrop',true);
    await pair('safe',null,false,false);
    s.set_boolean('safe-backdrop',false);
    s.set_string('theme-style','classic');
    await pair('classic',null,false,false);
    s.set_string('theme-style','liquid');
    s.set_string('glass-quality','power-saving');
    await pair('economy',null,false,false);
    s.set_string('glass-quality','balanced');
    s.set_string('theme-color-mode','light');
    await pair('light-mode',f.actor);
    f.actor.set_translation(0,0,0);
    f.win.make_fullscreen();
    await pause(850);
    await pair('fullscreen',f.actor);
    f.win.unmake_fullscreen();
    await pause(650);
    for(const win of windows.reverse())await win.close();
    for(const o of osds)showLevel(o,.72,true);
    await pause(435);
    for(const o of osds){
        check(o.mapped&&card(o)?.actor.mapped,'display plate '+o._monitorIndex);
        check(rect(o._hbox).every((v,i)=>Math.abs(v-rect(card(o).actor)[i])<=1),'display aligned '+o._monitorIndex);
        o.cancel();
    }
    await until(()=>osds.every(o=>!o.mapped && !card(o)?.view),'all OSD clones released');
    io.close();
}
