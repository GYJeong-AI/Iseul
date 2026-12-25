// Virtual device injection to compositor paint, not display latency.
// A sample counts only when the card has the exact requested coordinates,
// or the quick-settings popup is mapped with nonzero effective opacity.
import Clutter from 'gi://Clutter';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {devices,normal,now} from './devices.js';
import {meta} from './performance.js';
import {refresh} from './refresh.js';

export async function exercise(ctx) {
    const {actor,check,s,entries,save,pause,until,rect}=ctx;
    const io=devices(ctx);
    const menu=Main.panel.statusArea.quickSettings.menu;
    const time=()=>now()/1e3;
    const detail={screen:rect(global.stage),hold:[],sparse:[],continuous:[],menu:[],events:[]};
    let queue=null,current=null,burst=false,lastPaint=0;
    await io.move(510,590,190);
    await io.move(533,631,390);
    await normal(ctx);
    if(!ctx.legacy) detail.hz=await refresh(ctx);
    s.set_int('drag-hold-ms',400);
    if(!ctx.legacy)s.set_boolean('layout-locked',false);
    s.set_string('positions','{}');
    await pause(560);
    const item=entries().get('calendar');
    const card=actor('calendar');
    const start=[card.x,card.y];
    const capture=global.stage.connect('captured-event',(_actor,event)=>{
        if(current && current.captured===undefined && event.type()===Clutter.EventType.BUTTON_PRESS)
            current.captured=time();
        return Clutter.EVENT_PROPAGATE;
    });
    // While grabbed, motion can bypass the global stage capture entirely.
    // Timestamp the exact same controller entry point in the two builds.
    const dispatch=item.drag._event;
    item.drag._event=function(event){
        if(queue && event.type()===Clutter.EventType.MOTION){
            const [x,y]=event.get_coords();
            const target=queue.get(Math.round(x)+'_'+Math.round(y));
            if(target && target.captured===undefined)target.captured=time();
        }
        return dispatch.call(this,event);
    };
    const paint=global.stage.connect('after-paint',()=>{
        const t=time();
        if(current && !current.painted && current.captured!==undefined){
            if((current.kind==='hold' && item.drag.active) ||
                (current.kind==='menu' && menu.isOpen && menu.actor.mapped && menu.actor.get_paint_opacity()>0))
                current.painted=t;
        }
        if(queue){
            const key=Math.round(card.x-start[0]+baseX)+'_'+Math.round(card.y-start[1]+baseY);
            const v=queue.get(key);
            if(v && !v.painted){
                v.painted=t;
                if(burst && lastPaint)v.period=t-lastPaint;
                lastPaint=t;
            }
        }
    });
    const [baseX,baseY]=io.point(item.drag.handle);
    detail.start=[...start,baseX,baseY];
    const inject=(x,y)=>{
        const request={x,y,requested:time()};
        queue.set(x+'_'+y,request);
        io.pointer.notify_absolute_motion(now(),x,y);
        return request;
    };
    try {
        check(start[0]>=0 && start[1]>=0,'calendar within stage');
        await io.move(baseX,baseY,320);
        current={kind:'hold',requested:time()};
        detail.hold.push(current);
        io.button(true);
        await pause(610);
        check(item.drag.active,'long press grabbed');
        queue=new Map();
        for(let i=1;i<=64;i++) {
            const x=baseX+Math.round(i*3),y=baseY+84+Math.round(70*Math.sin(i*.2));
            detail.sparse.push(inject(x,y));
            await pause(49+i%4);
        }
        await pause(138);
        save('latency',detail);
        check(detail.sparse.filter(x=>x.painted && x.captured).length>=56,'single inputs observed');
        queue=new Map();
        lastPaint=0;
        burst=true;
        const cpu=meta('self');
        const begin=time();
        for(let i=0;i<320;i++){
            detail.continuous.push(inject(baseX+193+i,baseY+115+Math.round(88*Math.sin(i*.049))));
            await pause(8);
        }
        const duration=(time()-begin)/1e3;
        detail.continuousShellCPU=(meta('self').ticks-cpu.ticks)*100/duration;
        detail.continuousSec=duration;
        await pause(155);
        save('latency',detail);
        check(detail.continuous.at(-1).painted,'burst final position reached');
        check(detail.continuous.filter(x=>x.painted).length>40,'continuous motion');
        io.button(false);
        await pause(220);
        check(!item.drag.active,'released');
        queue=current=null;
        const target=Main.panel.statusArea.quickSettings;
        const [x,y]=io.point(target);
        await io.move(x,y,550);
        for(let i=0;i<8;i++){
            current={kind:'menu',requested:time()};
            detail.menu.push(current);
            io.button(true);
            await pause(55);
            io.button(false);
            await until(()=>current.painted,'menu painted');
            await pause(228);
            check(menu.isOpen && menu.actor.mapped,'menu visible '+i);
            await io.key(Clutter.KEY_Escape);
            await until(()=>!menu.isOpen,'closed with Escape');
            await pause(230);
        }
        await io.move(892,652,180);
    } finally {
        item.drag._event=dispatch;
        global.stage.disconnect(capture);
        global.stage.disconnect(paint);
        io.close();
        save('latency',detail);
    }
}
