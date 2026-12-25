// Private sources and native Shell controls. No D-Bus alarm, sound or system changes.
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as MessageTray from 'resource:///org/gnome/shell/ui/messageTray.js';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';
import Clutter from 'gi://Clutter';
import System from 'system';
import {devices,normal} from './devices.js';
import {privateBanners} from './banner_scene.js';
import {settle} from './banner_timeout.js';
import {fixture} from './window.js';

function descend(actor, fn) {
    if(fn(actor))return actor;
    for(const child of actor.get_children()){
        const result=descend(child,fn);
        if(result)return result;
    }
    return null;
}

export async function exercise(ctx) {
    const {ext,s,check,save,until,rect,shot,pause}=ctx;
    const io=devices(ctx);
    await io.move(620,578,320);
    await normal(ctx);
    const {send,tray,cleanup}=privateBanners(ctx);
    const sys=new Gio.Settings({schema_id:'org.gnome.desktop.interface'});
    const a11y=new Gio.Settings({schema_id:'org.gnome.desktop.a11y.interface'});
    const high=a11y.get_boolean('high-contrast');
    const motion=sys.get_boolean('enable-animations');
    const m=Main.layoutManager.primaryMonitor;
    const client=await fixture(ctx,864,445,'ocean');
    client.position(m.x+Math.floor((m.width-864)/2),m.y+8);
    const cards=()=>Array.from(ext.panel.polish.cards).filter(([a])=>a.has_style_class_name?.('notification-banner'));
    const current=()=>tray._banner??tray._bannerBin.get_children().find(a=>a.has_style_class_name?.('notification-banner'));
    const surface=()=>ext.panel.polish.cards.get(current())?.surface;
    const refs=[],seen=new WeakSet();
    let stage='action';
    const metrics={frames:0,multiple:0,mismatches:0,missing:0,pickLeaks:0,hiddenLeaks:0,queue:[],bad:[]};
    const track=global.stage.connect('after-paint',()=>{
        const active=cards().filter(([,c])=>c.surface?.actor?.mapped);
        if(active.length>1)metrics.multiple++;
        const a=current();
        if(!a?.mapped){
            if(active.length)metrics.hiddenLeaks++;
            return;
        }
        if(!a.has_allocation()||a.get_paint_opacity()<8)return;
        metrics.frames++;
        const b=surface(),p=b?.actor;
        if(!p?.mapped || !p.has_allocation()) {
            metrics.missing++;
            return;
        }
        if(!seen.has(b)){
            refs.push(new WeakRef(b));
            seen.add(b);
        }
        const box=rect(a),plate=rect(p);
        if(box.some((x,i)=>Math.abs(x-plate[i])>1)||Math.abs(a.get_paint_opacity()-p.get_paint_opacity())>1) {
            metrics.mismatches++;
            if(metrics.bad.length<40)metrics.bad.push({stage,frame:metrics.frames,box,plate,face:rect(b.face),
                content:rect(b.content),style:p.style_class,key:b.signature,raw:[a.width,a.height,p.width,p.height],
                request:[p.get_preferred_width(-1),p.get_preferred_height(-1)],source:b.source,
                opacity:a.get_paint_opacity(),alpha:p.get_paint_opacity(),hc:St.Settings.get().high_contrast});
        }
        if(p.reactive)metrics.pickLeaks++;
    });
    const show=async item=>{
        await until(()=>tray._notification===item&&current()?.mapped&&surface()?.actor?.mapped,'banner mapped');
        await until(()=>current().get_paint_opacity()>249,'banner legible');
        await pause(135);
    };
    const clear=async item=>{
        item.destroy();
        await until(()=>!current()&&!cards().length,'clean dismissal');
    };
    const action=async()=>{
        let invoked=0,activated=0;
        const item=send('Archive   ·   일정',MessageTray.Urgency.CRITICAL,'A longer notification with an action.\n두 번째 줄도 확인합니다.');
        item.addAction('확인',()=>invoked++);
        item.connect('activated',()=>activated++);
        await show(item);
        const a=current();
        await io.move(...io.point(a),470);
        await shot('interactive');
        const button=descend(a,c=>c instanceof St.Button&&c.mapped&&(c.label==='확인'||!!descend(c,n=>n instanceof St.Label&&n.text==='확인')));
        check(!!button,'native action visible');
        const hit=global.stage.get_actor_at_pos(Clutter.PickMode.REACTIVE,...io.point(button));
        check(hit===button||button.contains(hit),'action receives hit');
        await io.click(button);
        check(invoked===1&&activated===0,'exactly one action');
        await io.click([rect(a)[0]+84,rect(a)[1]+39]);
        check(activated===1&&invoked===1,'native notification click');
        await io.move(642,638);
        await clear(item);
    };
    const update=async()=>{
        stage='update';
        const item=send('A message',MessageTray.Urgency.CRITICAL);
        await show(item);
        for(let i=0;i<12;i++) {
            item.body=i%2?'One line':'알림이 갱신되었습니다\nNext item\nThird line';
            await pause(81);
        }
        await pause(330);
        check(surface()?.source==='scene'&&surface()?.view?.sources.has(client.actor),'actual client in view');
        stage='block';
        tray.bannerBlocked=true;
        await until(()=>!surface()?.actor?.mapped&&!surface()?.view,'blocked banner releases clients');
        tray.bannerBlocked=false;
        await until(()=>surface()?.source==='scene','client restored');
        for(const [key,val] of [['safe-backdrop',true],['safe-backdrop',false],['theme-style','classic'],['theme-style','liquid']]){
            stage=key+'-'+val;
            if(typeof val==='boolean')s.set_boolean(key,val);else s.set_string(key,val);
            await pause(342);
            check(!!surface()?.actor.mapped && (surface()?.source==='scene')===(val===false||val==='liquid'),key+' '+val);
        }
        stage='contrast';
        a11y.set_boolean('high-contrast',true);
        await pause(445);
        check(St.Settings.get().high_contrast&&!surface()?.view,'high contrast removes texture');
        stage='back';
        a11y.set_boolean('high-contrast',false);
        await until(()=>surface()?.source==='scene','contrast restored');
        await clear(item);
    };
    const burst=async n=>{
        stage='batch-'+n;
        const items=Array.from({length:5},(_,i)=>send('Batch '+n+'  ·  '+i));
        const sample=()=>({current:items.indexOf(tray._notification),state:tray._notificationState,
            blocked:!!tray._bannerBlocked,queue:tray.queueCount,animations:sys.get_boolean('enable-animations'),
            visible:current()?.visible??false,mapped:current()?.mapped??false,plates:cards().length});
        const trace=[sample()];
        let delivered=0;
        while(tray._notification || tray.queueCount>0) {
            save('queue-trace',{n,trace});
            if(!tray._notification&&tray.queueCount>0&&!sys.get_boolean('enable-animations')){
                // Stock GNOME 50 synchronously finalizes the prior banner and
                // defers the next to a policy change. Exercise a real block /
                // unblock cycle here and verify native scheduling separately.
                tray.bannerBlocked=true;
                await pause(110);
                tray.bannerBlocked=false;
            }
            await until(()=>tray._notification && items.includes(tray._notification),'expected notification');
            const item=tray._notification;
            stage='batch-'+n+'-'+delivered;
            await show(item);
            check(cards().length===1,'one plate '+n+'/'+delivered);
            if(n===0&&delivered===1)await shot('queue');
            delivered++;
            tray._expireNotification();
            await until(()=>tray._notification!==item,'advance');
            await pause(90);
            trace.push(sample());
        }
        for(const item of items)if(!item._destroyed)item.destroy();
        await until(()=>!current()&&!cards().length,'queue empty');
        metrics.queue.push(delivered);
        check(delivered>=2&&delivered<=items.length,'native queue drains '+n);
    };
    try {
        s.set_string('theme-style','liquid');
        s.set_boolean('safe-backdrop',false);
        await pause(620);
        await action();
        await update();
        const rounds=Number(GLib.getenv('DWN_ROUNDS')||10);
        for(let i=0;i<rounds;i++){
            if(i===Math.floor(rounds/2))sys.set_boolean('enable-animations',false);
            await burst(i);
            save('banner-stress',metrics);
        }
        for(let i=0;i<6;i++){
            await pause(206);
            System.gc();
        }
        metrics.created=refs.length;
        metrics.alive=refs.filter(r=>r.deref()).length;
        save('banner-stress',metrics);
        check(metrics.frames>10&&!metrics.multiple&&!metrics.hiddenLeaks,'single plate only when mapped');
        check(!metrics.pickLeaks&&!metrics.missing&&!metrics.mismatches,'registration and hit testing');
        check(!metrics.alive,'notification surfaces reclaimed');
        // An early expiration does not cancel GNOME's original timeout.
        // Preserve all timing and ownership tests above, then let it finish.
        await settle(ctx,tray);
    } finally {
        global.stage.disconnect(track);
        tray.bannerBlocked=false;
        a11y.set_boolean('high-contrast',high);
        sys.set_boolean('enable-animations',motion);
        cleanup();
        io.close();
        await client.close();
    }
}
