import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import {devices,normal} from './devices.js';
export async function exercise(ctx){
    const {ext,check,rect,entries,s,ids,until,shot,pause,save,actor}=ctx;
    const io=devices(ctx);
    const {key,notify}=io;
    await io.move(520,510,130);
    await io.move(543,563,350);
    await normal(ctx);
    s.set_string('ui-language','ko');
    await pause(732);
    const tile=id=>entries().get(id).tile;
    const group=ext.board.adapter.widgetGroup;
    const groups=()=>Main.ctrlAltTabManager._items.filter(item=>item.root===group);
    check(groups().length===1,'one desktop switcher group');
    const result=[],events=[];
    const note=(owner,event)=>{
        if(event.type()===Clutter.EventType.KEY_PRESS)
            events.push({owner,key:event.get_key_symbol(),state:event.get_state(),
                grab:!!global.stage.get_grab_actor(),target:global.stage.get_key_focus()?.style_class});
        return Clutter.EVENT_PROPAGATE;
    };
    const signal=global.stage.connect('captured-event',(_a,e)=>note('stage',e));
    for(const [name,who] of [['layer',group],['card',actor('calendar')],['title',tile('calendar').title]]){
        who.connect('captured-event',(_a,e)=>note(name+'-capture',e));
        who.connect('key-press-event',(_a,e)=>note(name+'-bubble',e));
    }
    const mark=tag=>{
        const focus=global.stage.get_key_focus();
        result.push({tag,name:focus?.accessible_name,actor:focus?.name,cls:focus?.style_class,
            inside:!!focus && group.contains(focus),grab:global.stage.get_grab_actor()?.name,
            keys:new Gio.Settings({schema_id:'org.gnome.desktop.wm.keybindings'}).get_strv('switch-panels')});
        save('keyboard',result);
        save('key-events',events);
        return focus;
    };
    try{
        notify(Clutter.KEY_Control_L,true);
        await pause(70);
        notify(Clutter.KEY_Alt_L,true);
        await pause(92);
        notify(Clutter.KEY_Tab,true);
        await pause(126);
        mark('tab-down');
        notify(Clutter.KEY_Tab,false);
        await pause(380);
        const popup=Main.ctrlAltTabManager._popup;
        mark('switcher');
        await shot('switcher');
        check(!!popup || group.contains(global.stage.get_key_focus()),'native switcher popup or direct focus');
        if(popup){
        let guard=0;
        while(popup._items[popup._selectedIndex]?.root!==group && guard++<10)
            await key(Clutter.KEY_Right);
        check(popup._items[popup._selectedIndex]?.root===group,'keyboard selection');
        await pause(250);
        await shot('selected');
        }
    }finally{
        notify(Clutter.KEY_Alt_L,false);
        notify(Clutter.KEY_Control_L,false);
    }
    await pause(420);
    await shot('focus');
    check(mark('entry')===tile('calendar').title,'entry focus');
    await key(Clutter.KEY_Tab);
    const next=mark('forward');
    global.stage.disconnect(signal);
    check(next===tile('calendar').edit,'Tab to edit');
    await key(Clutter.KEY_Tab,Clutter.KEY_Shift_L);
    check(mark('previous')===tile('calendar').title,'Shift-Tab back');
    const x=actor('calendar').x;
    await key(Clutter.KEY_Right,Clutter.KEY_Control_L);
    await pause(160);
    check(actor('calendar').x===x+12,'move with keyboard');
    await key(Clutter.KEY_F6);
    check(mark('next group')===tile('todo').title,'F6 next');
    await key(Clutter.KEY_F6,Clutter.KEY_Shift_L);
    check(mark('prev group')===tile('calendar').title,'reverse F6');
    await key(Clutter.KEY_F6);
    await key(Clutter.KEY_Tab);
    if(ctx.reference)await key(Clutter.KEY_Tab);
    else {
        check(mark('more')===tile('todo').edit,'task menu reachable');
        await key(Clutter.KEY_space);
        await pause(320);
        check(tile('todo').menu?.isOpen,'open task menu from keyboard');
        if(global.stage.get_key_focus()!==tile('todo').add)await key(Clutter.KEY_Down);
    }
    check(mark('add')===tile('todo').add,'add reachable');
    await key(Clutter.KEY_space);
    await pause(80);
    check(tile('todo').editor.visible,'keyboard activation');
    await io.text('journal');
    await pause(140);
    await shot('typed');
    check(tile('todo').input.get_text()==='journal','keyboard edits');
    await key(Clutter.KEY_Escape);
    check(!tile('todo').editor.visible && mark('cancel')===(ctx.reference?tile('todo').add:tile('todo').edit),'cancel restores focus');
    await key(Clutter.KEY_Escape);
    const after=mark('escape');
    check(!after||!group.contains(after),'leave group with Escape');
    for(const id of ids) s.set_boolean(id+'-visible',false);
    await pause(250);
    check(!group.mapped,'no inaccessible shortcut on empty desktop');
    for(const id of ids)s.set_boolean(id+'-visible',true);
    await pause(450);
    check(group.mapped&&groups().length===1,'only one group after refresh');
    const cal=entries().get('calendar');
    await io.move(...io.point(cal.tile.title));
    io.button(true);
    await pause(s.get_int('drag-hold-ms')+140);
    check(cal.drag.active,'native pointer grab');
    const [a,b]=io.point(cal.tile.title);
    await io.move(a+57,b+93);
    io.button(false);
    await pause(200);
    check(!cal.drag.active&&!global.stage.get_grab_actor(),'pointer released');
    io.close();
}
