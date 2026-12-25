import {taskAction} from './task_flow.js';
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import {devices,normal} from './devices.js';

export async function exercise(ctx){
    const {s,entries,actor,pause,check,rect,shot,until}=ctx;
    const io=devices(ctx);
    const {click,move,key,text}=io;
    await move(470,510);
    await normal(ctx);
    await io.move(540,570,350);
    await normal(ctx);
    s.set_string('ui-language','ko');
    await pause(670);
    const tile=entries().get('todo').tile;
    const data=()=>tile.store.data;
    const active=i=>tile.rows.has(String(i));
    const path=GLib.get_user_data_dir()+'/desktop-widgets-next/tasks.json';
    const contents=()=>new TextDecoder().decode(GLib.file_get_contents(path)[1]);
    const frame=async name=>{
        await pause(250);
        const box=rect(actor('todo'));
        check(box[2]>200 && box[3]<620,name+' card fits');
        await shot(name,box);
    };
    try {
        await until(()=>tile.store.ready,'task list ready');
        check(data().activeTotal===31 && data().completedTotal===10000,'31 active, 10000 completed');
        check(data().active.length===25&&data().completed.length===25,'bounded in-memory list');
        check(tile.rows.size===5 && tile.pager.pages===7 && active(0),'visible first page');
        await frame('first');
        for(let i=1;i<=6;i++){
            await click(tile.pager.next);
            await until(()=>active(i*5),'page '+i);
            check(tile.rows.size===(i===6?1:5),'page length '+i);
        }
        check(!tile.pager.next.reactive&&data().activeOffset===25,'second data window');
        await click(tile.pager.prev);
        await click(tile.pager.prev);
        await until(()=>active(20),'back across load boundary');
        await taskAction({...ctx,io},tile,'history');
        check(tile.showCompleted && tile.pager.pages===2000,'history pages');
        await click(tile.find);
        check(tile.searchRow.visible,'search button');
        await text('garden');
        await until(()=>tile.rows.size===1 && data().search==='garden','narrowed');
        const [id]=tile.rows.keys();
        check(tile.rows.get(id).task.text==='Searchable garden','case-insensitive history lookup');
        await frame('history-result');
        await click(tile.rows.get(id).completeButton);
        await until(()=>!tile.saving&&!tile.rows.size,'restore filtered completed');
        check(data().completedTotal===0 && data().activeTotal===1,'history to active');
        await taskAction({...ctx,io},tile,'history');
        check(tile.rows.has(id),'filtered active result');
        await click(tile.exitSearch);
        await until(()=>active(0),'search close to page one');
        const probes=[];
        const trace=stage=>{
            const button=tile.rows.get('0')?.editButton;
            const focus=global.stage.get_key_focus();
            const p=button&&io.point(button);
            const hit=p&&global.stage.get_actor_at_pos(Clutter.PickMode.REACTIVE,...p);
            probes.push({stage,allocated:button?.has_allocation(),mapped:button?.mapped,
                rect:button&&rect(button),point:p,pointer:global.get_pointer().slice(0,2),
                hit:!!hit&&(hit===button||button.contains(hit)),key:focus?.accessible_name??null,
                focus:tile.input.clutter_text===focus,editor:tile.editor.visible,id:tile.editId,text:tile.input.get_text()});
        };
        trace('before');
        await click(tile.rows.get('0').editButton);
        trace('after');
        await key(Clutter.KEY_a,Clutter.KEY_Control_L);
        trace('select');
        await text('draft');
        trace('typed');
        ctx.save('editor',probes);
        if(tile.input.get_text()!=='draft')await shot('failure');
        check(tile.input.get_text()==='draft','draft in editor');
        const initial=contents();
        check(initial.includes('112345678901234567890123'),'exact extension metadata');
        const external=initial.replace('"일정 0"','"업데이트된 일정"');
        check(initial!==external,'target located');
        GLib.file_set_contents(path,external);
        await key(Clutter.KEY_Return);
        await until(()=>tile.blocked&&tile.reload.visible,'reload offered on conflict');
        check(contents()===external && tile.input.get_text()==='draft','external edit and draft intact');
        await frame('conflict');
        await click(tile.reload);
        await until(()=>!tile.blocked && !tile.editId,'new draft');
        check(tile.input.get_text()==='draft'&&tile.rows.get('0').task.text==='업데이트된 일정','both versions visible');
        await frame('resolved');
        await key(Clutter.KEY_Return);
        await until(()=>data().activeTotal===33,'copy as new item');
        check(contents().includes('"draft"')&&contents().includes('업데이트된 일정'),'no overwrite');
        await taskAction({...ctx,io},tile,'add');
        await key(Clutter.KEY_f,Clutter.KEY_Control_L);
        check(tile.searchRow.visible,'Ctrl+F reaches search');
        for(const part of ['d','dr','no match','draf','draft'])tile.search.set_text(part);
        await until(()=>data().search==='draft'&&tile.rows.size===1,'latest search wins');
        await key(Clutter.KEY_Escape);
        await until(()=>!tile.searchRow.visible && data().search==='','escape clears search');
        check(data().all===10032,'total after restoration and add');
    }finally{io.close();}
}
