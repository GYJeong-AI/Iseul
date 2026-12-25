import {taskAction} from './task_flow.js';
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {devices,normal} from './devices.js';

export async function exercise(ctx) {
    const {ext,uuid,actor,s,dir,rect,shot,check,entries,until,pause,save}=ctx;
    const io=devices(ctx);
    const {click,button,move,key,point,text}=io;
    const snapshots=[];
    const step=name=>{snapshots.push({name,count:ctx.checks.length,calendar:rect(actor('calendar')),
        grab:global.stage.get_grab_actor()?.name??null,checks:ctx.checks.slice()});save('steps',snapshots);};
    s.set_string('ui-language','ko');
    await pause(720);
    // A newly-created virtual pointer starts at (0,0), the GNOME overview
    // hot corner. Prime both absolute axes away from all targets before clicks.
    await io.move(510,590,200);
    await io.move(550,610,480);
    await normal(ctx);
    await pause(360);
    const entry=ext.dock.entries.values().next().value;
    const panel=ext.panel;
    const icons=await until(()=>{
        const all=entry.native.dash.getAppIcons().filter(i=>i.mapped && i.app?.get_id());
        return all.length>=2?all.slice(0,2):null;
    },'two native dock applications');
    const original=icons.map(i=>i.activate);
    const hits=icons.map(()=>0);
    // Keep native hit testing through the action boundary but do not launch
    // file managers or settings outside the test.
    icons.forEach((icon,i)=>{icon.activate=()=>hits[i]++;});
    const trace=[];
    function chain(src) {
        const names=[];
        for(let a=src;a&&names.length<9;a=a.get_parent()) names.push(a.constructor.name+' '+(a.name??''));
        return names;
    }
    const tracker=global.stage.connect('captured-event',(_a,event)=>{
        if([Clutter.EventType.BUTTON_PRESS,Clutter.EventType.BUTTON_RELEASE].includes(event.type())) {
            trace.push([event.type(),...event.get_coords(),chain(ext.board.adapter.eventActor(event))]);
        }
        return Clutter.EVENT_PROPAGATE;
    });
    const dock=async()=>{
        const before=hits.slice();
        for(const icon of icons) {
            const center=point(icon);
            trace.push([icon.app.get_id(),rect(icon),chain(global.stage.get_actor_at_pos(Clutter.PickMode.REACTIVE,...center)),
                'grab '+global.stage.get_grab_actor()?.name,'slide '+entry.native._slider.slide_x]);
            await click(icon);
        }
        trace.push(['after',hits.slice(),global.get_pointer().slice(0,2)]);
        save('click-trace',trace);
        check(hits.every((n,i)=>n===before[i]+1),'each dock action received one click '+JSON.stringify(hits));
    };
    const tile=id=>entries().get(id).tile;
    const hold=async(id='calendar')=>{
        await move(...point(tile(id).title));
        button(true);
        await pause(s.get_int('drag-hold-ms')+190);
    };
    try {
        check(global.get_pointer()[0]===550&&global.get_pointer()[1]===610,'both pointer axes initialized');
        await dock();
        step('before');
        const cal=entries().get('calendar');
        const [x,y]=rect(actor('calendar'));
        const initial=s.get_string('positions');
        await click(tile('calendar').title);
        check(!cal.drag.active&&!cal.drag._pending,'short click releases pending hold');
        await hold();
        check(cal.drag.active,'hold starts a pointer grab');
        let [a,b]=point(tile('calendar').title);
        await move(a+87,b+134);
        check(rect(actor('calendar'))[0]===x+87,'title drag follows pointer');
        check(s.get_string('positions')===initial,'drag does not save before release');
        button(false);
        await pause(230);
        const stored=s.get_string('positions');
        check(stored!==initial && !cal.drag.active,'release commits one anchor');
        await shot('moved');
        await dock();
        await hold();
        [a,b]=point(tile('calendar').title);
        await move(a+124,b+77);
        await key(Clutter.KEY_Escape);
        button(false);
        await pause(230);
        check(!cal.drag.active&&actor('calendar').x===x+87&&stored===s.get_string('positions'),'Escape cancels move');
        s.set_boolean('layout-locked',true);
        await hold();
        check(!cal.drag._pending&&!cal.drag.active,'layout lock');
        button(false);
        s.set_boolean('layout-locked',false);
        await pause(160);
        global.stage.set_key_focus(tile('calendar').title);
        await key(Clutter.KEY_Right,Clutter.KEY_Control_L);
        await pause(170);
        check(actor('calendar').x===x+99,'Ctrl+Right keyboard move');
        global.stage.set_key_focus(null);
        await dock();
        step('drag');
        s.set_string('positions','{}');
        await pause(250);
        const tasks=tile('todo');
        const data=()=>tasks.store.data;
        const count=data().active.length;
        await taskAction({...ctx,io},tasks,'add');
        await until(()=>tasks.editor.visible,'task entry visible');
        await key(Clutter.KEY_Return);
        check(data().active.length===count,'empty task rejected');
        await text('plan');
        await shot('typing');
        check(tasks.input.get_text()==='plan','keyboard types in widget');
        await key(Clutter.KEY_Return);
        await until(()=>data().active.length===count+1,'task persisted');
        await pause(330);
        const id=data().active.at(-1).id;
        check(tasks.rows.has(id),'new row appears');
        await click(tasks.rows.get(id).editButton);
        await key(Clutter.KEY_a,Clutter.KEY_Control_L);
        await text('edit');
        await key(Clutter.KEY_Return);
        await until(()=>data().active.at(-1).text==='edit','edit saved');
        await pause(190);
        await click(tasks.rows.get(id).completeButton);
        await until(()=>data().completed.some(t=>t.id===id)&&!tasks.saving,'completion persistent');
        await taskAction({...ctx,io},tasks,'history');
        await pause(240);
        await shot('history');
        check(tasks.showCompleted && tasks.rows.has(id),'completed item in history');
        await click(tasks.rows.get(id).completeButton);
        await until(()=>data().active.length===count+1,'restore saved');
        await taskAction({...ctx,io},tasks,'history');
        await pause(300);
        if(!ctx.reference)await click(tasks.rows.get(id).editButton);
        const remove=ctx.reference?tasks.rows.get(id).get_last_child():tasks.remove;
        await click(remove);
        check((ctx.reference?tasks.rows.get(id):tasks).confirming && data().active.length===count+1,'delete requires another press');
        await click(remove);
        await until(()=>data().active.length===count,'explicit delete');
        const persisted=JSON.parse(new TextDecoder().decode(GLib.file_get_contents(
            GLib.get_user_data_dir()+'/desktop-widgets-next/tasks.json')[1]));
        check(persisted.active.length===count&&!persisted.active.some(t=>t.id===id),'on-disk tasks round trip');
        await taskAction({...ctx,io},tasks,'add');
        await text('draft');
        await key(Clutter.KEY_Escape);
        await taskAction({...ctx,io},tasks,'add');
        check(tasks.input.get_text()==='draft','unsaved input preserved');
        await key(Clutter.KEY_Escape);
        await dock();
        step('planner');
        await click(panel.metrics);
        check(panel.metrics.menu.isOpen,'metrics button opens');
        await pause(340);
        await shot('metrics');
        await key(Clutter.KEY_Escape);
        await pause(380);
        check(!panel.metrics.menu.isOpen,'Escape closes menu');
        await dock();
        for(const theme of ['classic','liquid']) {
            s.set_string('theme-style',theme);
            await pause(360);
            await hold();
            [a,b]=point(tile('calendar').title);
            await move(a+121,b+32);
            const token=Main.pushModal(Main.layoutManager.panelBox);
            await pause(110);
            check(!cal.drag.active&&!cal.drag._pending,'modal cancels grab '+theme);
            Main.popModal(token);
            button(false);
            await pause(300);
            await dock();
            await move(...point(tile('calendar').title));
            button(true);
            await pause(70);
            const other=Main.pushModal(Main.layoutManager.panelBox);
            await pause(s.get_int('drag-hold-ms')+120);
            check(!cal.drag.active,'pending drag cannot steal modal '+theme);
            Main.popModal(other);
            button(false);
            await pause(250);
            await dock();
        }
        step('modals');
        s.set_boolean('music-visible',true);
        await pause(370);
        check(entries().size===7&&actor('music').mapped,'music empty state');
        await shot('empty-music');
        for(let n=0;n<22;n++) {
            s.set_boolean('music-visible',n%2===1);
            s.set_boolean('network-visible',n%2===1);
            await pause(23);
        }
        await pause(750);
        check(entries().size===7&&actor('network').mapped,'rapid toggles recover');
        check(ext.board.context.engine.count<=3,'subscriptions bounded');
        await dock();
        check(!global.stage.get_grab_actor(),'no input grab remains');
        save('hits',hits);
        step('done');
    } finally {
        global.stage.disconnect(tracker);
        io.close();
        await move(550,650,600);
        icons.forEach((icon,i)=>{icon.activate=original[i];});
    }
}
