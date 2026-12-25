// Private native input, real extension and real transaction helper. Use only
// lab data. Nothing from a user's personal task list enters this fixture.
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import {normal,devices} from './devices.js';
import {record} from './recording.js';

export async function exercise(ctx){
    const {check,until,save,entries,pause,shot,rect,actor,s,dir}=ctx;
    if(!GLib.get_user_data_dir().startsWith(dir+'/'))throw Error('private only');
    const io=devices(ctx);
    const {click,point,key}=io;
    await io.move(529,592,152);
    await normal(ctx);
    s.set_strv('linked-appearance',[]);
    s.set_string('theme-color-mode','dark');
    s.set_string('ui-language',GLib.getenv('DWN_NAMES')?'ko':'en');
    s.set_int('todo-width',300);
    s.set_int('todo-glass-blur',30);
    s.set_double('todo-glass-tint',.10);
    await pause(700);
    const tile=entries().get('todo').tile;
    const file=GLib.get_user_data_dir()+'/desktop-widgets-next/tasks.json';
    const data=()=>new TextDecoder().decode(GLib.file_get_contents(file)[1]);
    const items=['프로그램 검토','회의 일정 확인','할 일 목록 점검'];
    const fixed=JSON.stringify({version:1,active:items.map((text,i)=>({id:'item-'+i,
        createdAt:'2026-12-17',text,extra:{index:i}})),completed:[],marker:'fixture'}).replace('"index":0','"index":1234567891234567891234567');
    GLib.mkdir_with_parents(GLib.path_get_dirname(file),448);
    GLib.file_set_contents(file,fixed);
    await tile.read(true);
    await until(()=>tile.rows.size===3,'three tasks');
    const views={};
    const snap=async name=>{
        await pause(365);
        views[name]={box:rect(actor('todo')),header:rect(tile.header),menu:tile.menu?.isOpen?rect(tile.menu.actor):null,
            visible:tile.header.get_children().filter(c=>c.visible).length,
            rows:[...tile.rows.values()].map(r=>[rect(r),rect(r.completeButton),rect(r.editButton)])};
        save('task-views',views);
        await shot(name);
    };
    const idle=()=>until(()=>!tile.saving&&!tile.store.busy,'write settled');
    const run=async mark=>{
        await snap('tasks');
        if(ctx.reference){
            if(!GLib.getenv('DWN_CAPTURE'))return;
            // The installed baseline has no undo command after deletion.
            // Exercise its real history and use a disposable new item for
            // deletion. Do not simulate an undo or edit the fixture on disk.
            mark('edit');
            await click(tile.rows.get('item-0').editButton);
            await snap('editing');
            check(tile.editor.visible,'old edit visible');
            await key(Clutter.KEY_Escape);
            await until(()=>!tile.editor.visible,'close old editor');
            await pause(300);
            mark('complete');
            await click(tile.rows.get('item-1').completeButton);
            await until(()=>!tile.saving&&tile.rows.size===2,'complete');
            await click(tile.history);
            await snap('history');
            check(tile.rows.has('item-1')&&tile.showCompleted,'old completed item remains');
            mark('restore');
            await click(tile.rows.get('item-1').completeButton);
            await until(()=>!tile.saving&&JSON.parse(data()).active.length===3,'restore completed item');
            if(tile.showCompleted)await click(tile.history);
            await until(()=>!tile.showCompleted&&tile.rows.size===3,'active again');
            await snap('restored');
            mark('add');
            await click(tile.add);
            await pause(270);
            await io.text('new task');
            await key(Clutter.KEY_Return);
            await until(()=>!tile.saving&&tile.rows.size===4,'added');
            const fresh=[...tile.rows].find(([id])=>!id.startsWith('item-'))?.[1];
            check(!!fresh?.deleteButton?.mapped,'addition has separate trash');
            await snap('added');
            mark('remove');
            await click(fresh.deleteButton);
            await snap('confirm');
            check(fresh.confirming,'second click needed');
            mark('confirm');
            await click(fresh.deleteButton);
            await until(()=>!tile.saving&&tile.rows.size===3,'old delete');
            await io.move(538,652);
            await snap('removed');
            check(JSON.parse(data()).active.every(r=>r.id.startsWith('item-')),'only fixture rows remain');
            mark('end');
            return;
        }
        check(views.tasks.visible===2,'one menu and title');
        check([...tile.rows.values()].every(z=>!z.deleteButton),'no repeated trash');
        const pick=async action=>{
            await click(tile.edit);
            await until(()=>tile.menu?.isOpen,'task actions');
            await pause(266);
            check(action.mapped&&action.reactive,'reachable '+action.label.text);
            await click(action);
            await pause(270);
        };
        mark('open');
        await click(tile.edit);
        await snap('actions');
        check(tile.menu.isOpen&&tile.add.mapped&&tile.history.mapped,'menu entries');
        await key(Clutter.KEY_Escape);
        await pause(270);
        check(!tile.menu.isOpen,'escape closes menu');
        mark('edit');
        await click(tile.rows.get('item-0').editButton);
        await snap('editing');
        check(tile.remove.mapped,'delete only when editing');
        mark('remove');
        await click(tile.remove);
        await snap('confirm');
        check(tile.confirming && data()===fixed,'no mutation on first press');
        await key(Clutter.KEY_Escape);
        await pause(198);
        check(!tile.confirming&&data()===fixed,'escape cancels deletion');
        if(!tile.editor.visible)await click(tile.rows.get('item-0').editButton);
        await click(tile.remove);
        mark('confirm');
        await click(tile.remove);
        await idle();
        await until(()=>tile.rows.size===2,'delete');
        await snap('removed');
        check(!tile.rows.has('item-0')&&tile.undoState,'deleted once');
        await click(tile.edit);
        await snap('undo-menu');
        mark('undo');
        await click(tile.undo);
        await until(()=>!tile.saving&&tile.rows.size===3,'undo deletion');
        check(data()===fixed,'restored order, id, date, exact number and unknown metadata');
        await io.move(538,652);
        await snap('restored');
        mark('complete');
        await click(tile.rows.get('item-1').completeButton);
        await until(()=>!tile.saving&&tile.rows.size===2,'complete');
        await pick(tile.history);
        await snap('history');
        check(tile.rows.has('item-1')&&tile.showCompleted,'completed item remains');
        await pick(tile.undo);
        await until(()=>!tile.saving&&tile.rows.size===3,'undo completion');
        check(data()===fixed&&!tile.showCompleted,'complete can be undone');
        mark('add');
        await pick(tile.add);
        check(tile.editor.visible&&!tile.remove.visible,'new draft, no delete');
        await io.text('new task');
        await key(Clutter.KEY_Return);
        await until(()=>!tile.saving&&tile.rows.size===4,'added');
        await pick(tile.undo);
        await until(()=>!tile.saving&&tile.rows.size===3,'undid add');
        check(data()===fixed,'undo new task');
        await pick(tile.lookup);
        check(tile.searchRow.visible,'menu search');
        await key(Clutter.KEY_Escape);
        await until(()=>!tile.searchRow.visible,'exit search');
        await io.move(442,618);
        for(const theme of ['classic','liquid']){
            s.set_string('theme-style',theme);
            for(const mode of ['light','dark']){
                s.set_string('theme-color-mode',mode);
                await snap(theme+'-'+mode);
            }
        }
        mark('end');
    };
    try{
        if(GLib.getenv('DWN_CAPTURE'))await record(ctx,run);
        else await run(()=>{});
    } finally {io.close();}
}
