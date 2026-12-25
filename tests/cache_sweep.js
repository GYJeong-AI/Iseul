// Measure drawing, independent of local traffic and concurrently written
// mounts. Same 6 widgets, colours, motion and 1 Hz data in all cache modes.
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import {devices,normal} from './devices.js';
import {fixture} from './window.js';
import {meta} from './performance.js';
const clock=()=>GLib.get_monotonic_time()/1000;
export async function exercise(ctx) {
    const {s,ids,actor,entries,pause,check,save,rect,ext}=ctx;
    const io=devices(ctx);
    await io.move(480,580,410);
    await normal(ctx);
    s.set_boolean('topbar-visible',false);
    s.set_boolean('dock-visible',false);
    s.set_boolean('network-show-graph',true);
    s.set_boolean('storage-show-detail',true);
    s.set_strv('linked-appearance',[]);
    s.set_string('theme-style','liquid');
    s.set_string('theme-color-mode','light');
    for(const id of ids){
        s.set_int(id+'-glass-radius',24);
        s.set_int(id+'-glass-blur',24);
        s.set_double(id+'-glass-tint',.16);
    }
    ctx.setWallpaper('stripes.png');
    await pause(1160);
    await normal(ctx);
    const {storagePart}=await import(Gio.File.new_for_path(ext.path).get_uri()+'/platform/shared/storageModel.js');
    const board=ext.board;
    const net=entries().get('network').tile, disk=entries().get('storage').tile;
    disk.monitor.setActive(false);
    disk.monitor.refresh=()=>{};
    disk.onActivity=()=>{};
    net.onActivity(false);
    net.onActivity=()=>{};
    const update=(i)=>{
        const down=186980+Math.round(120025*Math.sin(i));
        net.render(['eth0',down,76000+i*105]);
        disk.render({parts:[storagePart({key:'system',path:'/'},1e12,640e9-i*123e6,350e9+i*123e6)],
            failed:0,loading:false});
    };
    const reset=()=>{
        for(let i=-19;i<=0;i++)update(i);
    };
    reset();
    await pause(510);
    const base=board.refreshCache;
    const extended=ctx.scenario==='cache_activity';
    let policy='all';
    let enabled=false,watch=0,last=0;
    // Experimental transition triggered by an actual Meta window resize or move.
    const motionCache=()=>{
        if(policy!=='burst')return;
        last=clock();
        if(enabled||watch)return;
        watch=board.life.timeout(0,()=>{
            watch=0;
            if(policy!=='burst')return;
            enabled=true;
            board.refreshCache(board.adapter.getMonitors());
            const expire=()=>{
                const delay=last+530-clock();
                if(delay>1){watch=board.life.timeout(Math.ceil(delay),expire);return;}
                watch=0;
                enabled=false;
                if(policy==='burst')board.refreshCache(board.adapter.getMonitors());
            };
            watch=board.life.timeout(535,expire);
        });
    };
    const dynamic=['storage','network'];
    board.refreshCache=function(monitors){
        base.call(this,monitors);
        if(policy==='all'||(policy==='burst'&&enabled))return;
        for(const [id,item] of this.entries){
            if(policy==='static' && !dynamic.includes(id))continue;
            item.surface.actor.set_offscreen_redirect(item.redirect);
        }
    };
    const geometry=()=>ids.map(id=>rect(actor(id)));
    const initial=JSON.stringify(geometry());
    const results=[];
    const reverse=!!GLib.getenv('DWN_DETAIL');
    const sequence=extended?(reverse?['burst','all','all','burst']:['all','burst','burst','all']):reverse?['static','all','off','off','all','static']:['off','static','all','all','static','off'];
    const step=async (name,client)=>{
        policy='reset';
        if(watch)board.life.cancel(watch);
        watch=0;
        enabled=false;
        if(client)client.win.move_frame(true,720,client.y);
        await pause(130);
        policy=name;
        board.refreshCache(board.adapter.getMonitors());
        reset();
        const move=t=>client.win.move_frame(true,Math.round(720+136*Math.sin(t*Math.PI/470)),client.y);
        if(client)move(0);
        await pause(560);
        check(JSON.stringify(geometry())===initial,'geometry fixed for '+name);
        const count=()=>ids.filter(id=>actor(id).get_offscreen_redirect()===Clutter.OffscreenRedirect.ALWAYS).length;
        const wanted={burst:0,off:0,static:4,all:6}[name];
        check(count()===wanted,name+' redirects');
        const frames=[],paint=[],samples=[],cached=[];
        let previous,index=0;
        const before=meta('self',true),t0=clock();
        const start=global.stage.connect('before-paint',()=>{previous=clock();});
        const stop=global.stage.connect('after-paint',()=>{
            const stamp=clock();
            frames.push(stamp-t0); if(extended)cached.push(enabled);
            if(previous)paint.push(stamp-previous);
        });
        const sampling=GLib.timeout_add(0,1000,()=>{
            samples.push(clock()-t0);update(++index);
            return GLib.SOURCE_CONTINUE;
        });
        const motion=client?GLib.timeout_add(0,16,()=>{
            if(!extended||clock()-t0<4100)move(clock()-t0);
            return GLib.SOURCE_CONTINUE;
        }):0;
        await pause(extended?(client?6180:15180):(client?4120:6180));
        const ms=clock()-t0;
        const after=meta('self',true);
        GLib.source_remove(sampling);
        if(motion)GLib.source_remove(motion);
        global.stage.disconnect(start);
        global.stage.disconnect(stop);
        const cpu=(after.ticks-before.ticks)*1e5/ms;
        results.push({name,mode:client?'move':'still',before,after,t0,ms,cpu,frames,paint,samples,cached,geometry:geometry()});
        save("cache-sweep",results);
        check(samples.length===(extended?(client?6:15):(client?4:6)),'same number of telemetry changes');
        check(count()===wanted,'cache policy stable');
        if(name==='burst'&&client)check(cached.filter(Boolean).length>120,'moving restores redirect');
    };
    let client=null;
    try{
        for(const k of sequence)await step(k,null);
        client=await fixture(ctx,660,392);
        client.win.move_frame(true,720,0);
        await pause(460);
        client.y=client.win.get_frame_rect().y;
        const actor=client.win.get_compositor_private();
        const handler=extended?actor.connect('notify::allocation',motionCache):0;
        try{for(const k of sequence)await step(k,client);}finally{if(handler)actor.disconnect(handler);}
    }finally{
        if(client)await client.close();
        board.refreshCache=base;
        board.refreshCache(board.adapter.getMonitors());
        io.close();
    }
}
