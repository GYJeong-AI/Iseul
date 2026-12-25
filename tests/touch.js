import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import {devices,normal,now} from './devices.js';

export async function exercise(ctx){
    const {check,entries,actor,shot,rect,save,until,pause,s}=ctx;
    const io=devices(ctx);
    await io.move(441,512,180);
    await io.move(554,596,440);
    await normal(ctx);
    s.set_string('ui-language','ko');
    await pause(520);
    const tile=id=>entries().get(id).tile;
    const drag=entries().get('calendar').drag;
    const finger=io.seat.create_virtual_device(Clutter.InputDeviceType.TOUCHSCREEN_DEVICE);
    const trace=[];
    const marks=[];
    const types=[Clutter.EventType.TOUCH_BEGIN,Clutter.EventType.TOUCH_UPDATE,Clutter.EventType.TOUCH_END,Clutter.EventType.TOUCH_CANCEL];
    const id=global.stage.connect('captured-event',(_a,event)=>{
        if(types.includes(event.type())){
            const seq=event.get_event_sequence();
            trace.push({timeUs:now(),type:event.type(),position:event.get_coords(),sequence:String(seq),
                slot:seq?.get_slot?.(),matchingSlot:seq?.get_slot?.()===drag._slot,active:drag.active,pending:drag._pending});
        }
        return Clutter.EVENT_PROPAGATE;
    });
    function mark(tag) {
        marks.push({tag,timeUs:now(),position:rect(actor('calendar')),active:drag.active,pending:drag._pending,
            grab:global.stage.get_grab_actor()?.name});
        save('touch',{marks,trace});
    }
    for(const signal of ['event','captured-event'])actor('calendar').connect(signal,(_a,event)=>{
        if(types.includes(event.type())){
            const seq=event.get_event_sequence();
            trace.push({timeUs:now(),signal,type:event.type(),position:event.get_coords(),sequence:String(seq),
                slot:seq?.get_slot?.(),matchingSlot:seq?.get_slot?.()===drag._slot,active:drag.active,pending:drag._pending});
        }
        return Clutter.EVENT_PROPAGATE;
    });
    const open=new Set();
    const down=(slot,x,y)=>{finger.notify_touch_down(now(),slot,x,y);open.add(slot);};
    const move=(slot,x,y)=>finger.notify_touch_motion(now(),slot,x,y);
    const up=slot=>{finger.notify_touch_up(now(),slot);open.delete(slot);};
    try{
        const [x0,y0]=rect(actor('calendar'));
        const [x,y]=io.point(tile('calendar').title);
        const delayMs=s.get_int('drag-hold-ms');
        const held=delayMs+220;
        mark('before');
        down(0,x,y);
        // Measure the contract from Clutter dispatch, not from enqueue on
        // the compositor input thread. Keep both stamps for diagnosing stalls.
        await until(()=>drag._pending || drag.active,'touch down delivered',1500);
        const start=trace.find(e=>e.signal==='event' && e.pending);
        check(!!start,'touch down starts hold');
        await until(()=>drag.active,'touch active',delayMs+1250);
        mark('held');
        const observedMs=(marks.at(-1).timeUs-start.timeUs)/1000;
        check(observedMs>=delayMs-5 && observedMs<=delayMs+220,'hold timing from event delivery');
        check(drag.active,'long touch grabs');
        const before=s.get_string('positions');
        move(0,x+24,y+40);
        await pause(170);
        mark('moved');
        check(Math.abs(actor('calendar').x-x0-24)<2,'primary touch moves widget');
        down(1,513,559);
        await pause(115);
        move(1,700,595);
        await pause(95);
        up(1);
        await pause(115);
        mark('other finger');
        check(drag.active && Math.abs(actor('calendar').x-x0-24)<2,'second touch does not steal or release grab');
        move(0,x+73,y+111);
        await pause(90);
        up(0);
        await pause(300);
        mark('dropped');
        check(!drag.active&&!global.stage.get_grab_actor()&&s.get_string('positions')!==before,'touch drop commits once');
        check(Math.abs(actor('calendar').x-x0-73)<2&&Math.abs(actor('calendar').y-y0-111)<2,'touch landing follows primary');
        const stored=s.get_string('positions');
        const [a,b]=io.point(tile('calendar').title);
        down(0,a,b);
        await until(()=>drag._pending,'second touch delivered',1500);
        await pause(22);
        move(0,a+34,b+36);
        await pause(held);
        up(0);
        await pause(140);
        mark('early movement');
        check(!drag.active&&stored===s.get_string('positions'),'movement before hold cancels');
        s.set_boolean('layout-locked',true);
        down(0,a,b);
        await pause(held);
        check(!drag.active,'locked ignores touch drag');
        up(0);
        await pause(190);
        await shot('touch');
        const tasks=tile('todo');
        if(!ctx.reference){
            down(0,...io.point(tasks.edit));
            await pause(163);
            up(0);
            await pause(360);
            check(tasks.menu?.isOpen&&tasks.add.mapped,'tap opens task menu');
        }
        down(0,...io.point(tasks.add));
        await pause(183);
        up(0);
        await pause(270);
        mark('tap');
        check(tasks.editor.visible,'tap activates task editor');
    }finally{
        for(const slot of open) up(slot);
        mark('end');
        global.stage.disconnect(id);
        drag.cancel();
        io.close();
    }
}
