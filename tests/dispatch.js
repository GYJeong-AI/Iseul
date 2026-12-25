// Record first-contact latency separately from the app's hold timer.
// Pointer coordinates deliberately fall on the wallpaper for the control.
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {devices,normal,now} from './devices.js';
export async function exercise(ctx) {
    const {until,pause,check,save,s,stock,entries}=ctx;
    const io=devices(ctx);
    await io.move(441,512,180);
    await io.move(554,596,440);
    await normal(ctx);
    const time=()=>now()/1000;
    const paints=[],ticks=[],rows=[];
    const start=time();
    const paint=global.stage.connect('after-paint',()=>paints.push(time()-start));
    const timer=GLib.timeout_add(0,10,()=>{ ticks.push(time()-start);return GLib.SOURCE_CONTINUE; });
    // Test-only cost probe. The manager connects some bound callbacks and
    // also calls _syncEnabled dynamically when the last device changes.
    const keyboard=Main.keyboard;
    const original=keyboard?._syncEnabled;
    const keyboardChanges=[];
    const current=()=>({time:time()-start,touch:io.seat.get_touch_mode?.(),osk:!!keyboard?.keyboardActor});
    if(original) keyboard._syncEnabled=function(...args) {
        const begin=current();
        try{return original.apply(this,args);}
        finally{keyboardChanges.push({begin,end:current()});}
    };
    let row;
    const id=global.stage.connect('captured-event',(_a,e)=>{
        if(row && e.type()===Clutter.EventType.TOUCH_BEGIN){
            row.delivery=time()-start;
            row.eventTime=e.get_time();
        }
        if(row && e.type()===Clutter.EventType.TOUCH_END) row.release=time()-start;
        return Clutter.EVENT_PROPAGATE;
    });
    try{
        if(!stock && !GLib.getenv('DWN_DETAIL'))s.set_string('ui-language','ko');
        const language=time()-start;
        await pause(520);
        const device=time()-start;
        const finger=io.seat.create_virtual_device(Clutter.InputDeviceType.TOUCHSCREEN_DEVICE);
        const ready=time()-start;
        const point=stock?[159,84]:io.point(entries().get('calendar').tile.title);
        for(const pos of [point,point,[733,637],[737,638],point]){
            row={pos,enqueued:time()-start};
            rows.push(row);
            finger.notify_touch_down(now(),0,...pos);
            row.sent=time()-start;
            try{
                await until(()=>row.delivery,'touch delivered',3500);
            } finally {
                finger.notify_touch_up(now(),0);
            }
            await until(()=>row.release,'touch released',3000);
            row.latency=row.delivery-row.enqueued;
            save('dispatch',{start,language,device,ready,paints,ticks,rows,keyboardChanges});
            await pause(220);
            await io.move(585,601,310);
        }
        check(rows.length===5 && rows.every(v=>v.delivery<=v.release),'all contacts received in order');
    }finally{
        if(original)keyboard._syncEnabled=original;
        global.stage.disconnect(id);
        global.stage.disconnect(paint);
        GLib.Source.remove(timer);
        io.close();
    }
}
