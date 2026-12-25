// Native notification source and real message-tray banner. Never enable
// banners on the user's session or play a sound.
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as MessageTray from 'resource:///org/gnome/shell/ui/messageTray.js';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import System from 'system';
import {fixture} from './window.js';
import {normal,devices,now} from './devices.js';
import {record} from './recording.js';

export function privateBanners({dir}) {
    if(GLib.getenv('DBUS_SYSTEM_BUS_ADDRESS')!==GLib.getenv('DBUS_SESSION_BUS_ADDRESS') ||
       !GLib.get_user_data_dir().startsWith(dir+'/'))throw Error('private only');
    const pref=new Gio.Settings({schema_id:'org.gnome.desktop.notifications'});
    const previous=pref.get_boolean('show-banners');
    pref.set_boolean('show-banners',true);
    const tray=Main.messageTray;
    const source=new MessageTray.Source({title:'Workspace',iconName:'dialog-information-symbolic'});
    tray.add(source);
    // Keep the source alive when an earlier item is dismissed.
    const send=(title='Ready for review',urgency=MessageTray.Urgency.NORMAL,body='Desktop Widgets   ·   확인이 필요합니다')=>{
        const item=new MessageTray.Notification({source,title,body,urgency,resident:true});
        source.addNotification(item);
        return item;
    };
    send('Earlier',MessageTray.Urgency.LOW);
    const cleanup=()=>{source.destroy();pref.set_boolean('show-banners',previous);};
    return {send,tray,cleanup};
}

export async function exercise(ctx){
    const {s,ext,save,until,check,shot,pause,rect}=ctx;
    const io=devices(ctx);
    await io.move(511,612,251);
    await normal(ctx);
    const {send,tray,cleanup}=privateBanners(ctx);
    const detailed=!!GLib.getenv('DWN_DETAIL');
    const walls=[],refs=[],records=[],errors=[],stats={frames:0,seen:0,released:0,missing:0};
    const get=()=>tray._banner??tray._bannerBin?.get_children().find(c=>c.has_style_class_name?.('notification-banner'));
    const lookup=t=>ext.panel.polish.cards.get(t)?.surface;
    const peak=(a,b)=>Math.max(...a.map((v,i)=>Math.abs(v-b[i])));
    const samples=[];
    let phase='begin',first=0;
    const track=global.stage.connect('after-paint',()=>{
        const t=get();
        if(!t?.mapped||!t.has_allocation())return;
        const opacity=t.get_paint_opacity();
        if(opacity<8)return;
        stats.frames++;
        const surface=lookup(t);
        const a=surface?.actor;
        if(!a?.mapped||!a.has_allocation()) {
            stats.missing++;
            return;
        }
        const box=rect(t),plate=rect(a);
        const delta=peak(box,plate);
        const alpha=Math.abs(opacity-a.get_paint_opacity());
        const data={phase,ms:(now()-first)/1000,box,plate,delta,alpha,opacity,source:surface.source};
        samples.push(data);
        if((delta>1||alpha>1)&&errors.length<40)errors.push(data);
    });
    const open=async(name)=>{
        phase=name;
        first=now();
        const item=send();
        const banner=await until(()=>tray._notification===item&&get()?.mapped&&get(),'real notification '+name);
        const surface=await until(()=>lookup(banner)?.actor.mapped&&lookup(banner),'glass attached '+name);
        await until(()=>banner.get_paint_opacity()>249,'banner visible');
        await pause(280);
        stats.seen++;
        if(surface.view)refs.push(new WeakRef(surface.view));
        return {item,banner,surface};
    };
    const close=async({item,banner,surface})=>{
        phase+='-exit';
        tray._expireNotification();
        await until(()=>!get(),'banner dismissed');
        await until(()=>!lookup(banner)&&surface._disposed&&!surface.view,'banner resources released');
        stats.released++;
        item.destroy();
        await pause(96);
    };
    const pair=async(name,client=null,eligible=true)=>{
        await shot(name+'-raw');
        const a=await open(name);
        const {banner:t,surface:b}=a;
        const row={name,box:rect(t),plate:rect(b.actor),bin:rect(tray._bannerBin),source:b.source,
            sampled:!!b.view?.sources?.has(client?.actor),client:client?.actor?rect(client.actor):null,
            opacity:t.get_paint_opacity(),alpha:b.actor.get_paint_opacity(),role:b.role,
            children:t.get_children().map(c=>[c.style_class,rect(c)])};
        records.push(row);
        save('banners',records);
        await shot(name);
        if(detailed && ['light','dark','ocean','lemon','moving','light-mode'].includes(name)){
            // Same, unchanged glass and bounds; subtract only the Shell text
            // to measure contrast independently from the background.
            const inner=t.get_children();
            const alphas=inner.map(c=>c.opacity);
            try {
                inner.forEach(c=>c.opacity=0);
                await pause(86);
                await shot(name+'-plate');
            } finally {inner.forEach((c,i)=>c.opacity=alphas[i]);}
        }
        check(peak(row.box,row.plate)<=1,name+' steady registration');
        if(!ctx.reference && eligible){
            check(row.source==='scene',name+' scene');
            if(client)check(row.sampled,name+' client');
        }
        if(!eligible)check(row.source!=='scene','fallback '+name);
        await close(a);
    };
    const m=Main.layoutManager.primaryMonitor;
    const left=m.x+Math.floor((m.width-826)/2),top=m.y+9;
    const launch=async(mode)=>{
        const f=await fixture(ctx,826,418,mode);
        walls.push(f);
        f.position(left,top);
        await pause(415);
        return f;
    };
    try {
        s.set_strv('linked-appearance',[]);
        s.set_string('theme-style','liquid');
        s.set_string('theme-color-mode','dark');
        s.set_string('topbar-mode','inherit');
        s.set_int('topbar-glass-blur',24);
        s.set_double('topbar-glass-tint',0);
        s.set_int('topbar-notification-transparency',0);
        s.set_boolean('safe-backdrop',false);
        await pause(540);
        check(!tray.bannerBlocked,'message tray ready');
        await pair('wall');
        for(const mode of ['light','dark','ocean','lemon']){
            const f=await launch(mode);
            await pair(mode,f);
        }
        const f=await launch('');
        await pair('moving',f);
        const part=await launch('transparent');
        await pair('layers',part);
        walls.pop();await part.close();
        if(GLib.getenv('DWN_CAPTURE')){
            await record(ctx,async mark=>{
                mark('open');
                const a=await open('record');
                mark('move');
                for(let i=0;i<95;i++){
                    f.position(left+i,top);
                    await pause(17);
                }
                mark('stop');
                await pause(185);
                mark('dismiss');
                await close(a);
                mark('hidden');
            });
        }
        s.set_boolean('safe-backdrop',true);
        await pause(260);
        await pair('safe',f,false);
        s.set_boolean('safe-backdrop',false);
        s.set_string('topbar-mode','light');
        await pause(280);
        await pair('light-mode',f);
        s.set_string('topbar-mode','inherit');
        s.set_string('theme-style','classic');
        await pause(260);
        await pair('classic',f,false);
        s.set_string('theme-style','liquid');
        if(detailed){
            for(const mode of ['movie','browser']){
                const f=await launch(mode);
                await until(()=>mode==='movie'?f.win.get_title().startsWith('Frame '):f.win.get_title()==='Local WebKit','ready '+mode,14000);
                const startTitle=f.win.get_title();
                await pair(mode,f);
                if(mode==='movie') {
                    const next=f.win.get_title();
                    check(Number(next.slice(6))>0 && startTitle!==next,'video advanced during notification');
                }
                walls.pop();await f.close();
            }
            const a=await open('hover');
            const box=rect(a.banner);
            await io.move(box[0]+53,box[1]+32,670);
            await shot('hover');
            await io.move(552,534,192);
            await close(a);
        }
        await pause(560);
        System.gc();await pause(204);System.gc();await pause(175);
        stats.live=refs.filter(r=>r.deref()).length;
        stats.maxDelta=Math.max(0,...samples.map(x=>x.delta));
        stats.maxAlpha=Math.max(0,...samples.map(x=>x.alpha));
        save('banner-checks',{stats,errors,samples});
        check(stats.seen>=10&&stats.seen===stats.released,'all banner objects released');
        check(stats.frames>8,'sampled native animation');
        if(!ctx.reference)check(!errors.length&&!stats.missing,'moving plate follows banner');
    } finally {
        global.stage.disconnect(track);
        cleanup();
        for(const f of walls.reverse())await f.close();
        io.close();
    }
}
