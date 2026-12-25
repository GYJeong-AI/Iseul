import {normal,devices,now} from './devices.js';
import Clutter from 'gi://Clutter';
export async function exercise(ctx) {
    const {save,entries,check,pause,until,s,rect}=ctx;
    const io=devices(ctx);
    await io.move(523,575,203);
    await normal(ctx);
    s.set_string('ui-language','ko');
    await pause(650);
    const t=entries().get('todo').tile;
    const log=[];
    const trace=[];
    const snapshot=(event,p)=>{
        const picked=p && global.stage.get_actor_at_pos(Clutter.PickMode.REACTIVE,...p);
        return {ms:now()/1000,event,point:p,mute:t.menu?._boxPointer?._muteInput,open:t.menu?.isOpen,
            hit:!!(picked&&t.add&&(picked===t.add||t.add.contains(picked))),
            box:t.add?.mapped?rect(t.add):null,editor:t.editor.visible};
    };
    const obs=global.stage.connect('captured-event',(_,e)=>{
        if([Clutter.EventType.BUTTON_PRESS,Clutter.EventType.BUTTON_RELEASE].includes(e.type()))
            trace.push(snapshot(e.type(),e.get_coords()));
        return Clutter.EVENT_PROPAGATE;
    });
    try {
        for(const [settle,duration] of [[130,85],[135,85],[210,80],[100,100],[180,85],[70,85],[135,136],[280,90],[135,85],[270,85]]){
            if(t.editor.visible)t.closeEditor();
            if(t.menu?.isOpen)t.menu.close(false);
            await pause(325);
            await io.move(...io.point(t.edit),106);
            io.button(true);await pause(59);io.button(false);
            const open=now();
            await pause(settle);
            await until(()=>t.menu?.isOpen&&t.add?.mapped,'menu opens');
            const p=io.point(t.add);
            const first=snapshot('target',p);
            await io.move(...p,duration);
            const before=snapshot('press',p);
            const index=trace.length;
            io.button(true);await pause(60);io.button(false);
            await pause(334);
            const row={settle,duration,first,before,events:trace.slice(index),open:open/1000,ok:t.editor.visible};
            log.push(row);save('rapid-task',log);
            check(row.before.hit,'visible centre stays in target '+log.length);
            if(settle>=210 || (row.before.hit && row.before.mute===false))
                check(row.ok,'accepted enabled native click '+log.length);
        }
    } finally {
        t.menu?.close(false);
        global.stage.disconnect(obs);
        io.close();
    }
}
