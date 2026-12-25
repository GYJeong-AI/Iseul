import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import Meta from 'gi://Meta';
import {fixture} from './window.js';
import {normal} from './devices.js';
export async function exercise(ctx) {
    const {ext,entries,actor,until,rect,check,s,shot,pause,save,dest}=ctx;
    check(GLib.getenv('DWN_PRIVATE_DAEMON') && GLib.getenv('DWN_X11')==='1' &&
        !Meta.is_wayland_compositor() && ext.board.adapter._x11,'isolated Mutter X11');
    await normal(ctx);
    for(const id of ctx.ids) if(id!=='todo') s.set_boolean(id+'-visible',false);
    s.set_string('ui-language','ko');
    await pause(680);
    const tasks=entries().get('todo').tile;
    const send=async(position,delta=null)=>{
        const args=position.slice();
        if(delta) args.push(position[0]+delta[0],position[1]+delta[1],s.get_int('drag-hold-ms')+240);
        const proc=Gio.Subprocess.new(['/usr/bin/python3','-B',GLib.getenv('DWN_SOURCE')+'/tests/xtest.py',...args.map(String)],
            Gio.SubprocessFlags.NONE);
        await new Promise(resolve=>proc.wait_async(null,(p,r)=>{p.wait_finish(r);resolve();}));
        if(!proc.get_successful()) throw Error('XTest input');
        await pause(210);
    };
    const center=a=>{
        const [x,y,w,h]=rect(a);
        return [Math.floor(x+.5*w),Math.floor(y+.5*h)];
    };
    const more=ctx.reference?tasks.add:tasks.edit;
    const toggleEditor=async()=>{
        await send(center(more));
        if(!ctx.reference){
            check(tasks.menu?.isOpen&&tasks.add.mapped,'menu on X11');
            await send(center(tasks.add));
        }
    };
    const log=[];
    const snap=async (tag,client=null)=>{
        const clicks=GLib.file_test(dest+'client-clicks.txt',GLib.FileTest.IS_REGULAR)?
            new TextDecoder().decode(GLib.file_get_contents(dest+'client-clicks.txt')[1]).trim().split('\n').length:0;
        log.push({tag,task:rect(actor('todo')),button:center(more),pointer:global.get_pointer().slice(0,2),
            client:client?rect(client):null,clicks,editing:tasks.editor.visible});
        save('x11',log);
        await shot(tag);
        return clicks;
    };
    await until(()=>tasks.store.ready,'tasks ready');
    await snap('before');
    await toggleEditor();
    await snap('editor');
    check(tasks.editor.visible,'XTest reaches the widget');
    await toggleEditor();
    check(!tasks.editor.visible,'second click closes editor');
    const initial=rect(actor('todo'));
    await send(center(tasks.title),[167,144]);
    await snap('dragged');
    check(Math.abs(actor('todo').x-initial[0]-167)<2 && Math.abs(actor('todo').y-initial[1]-144)<2,'native X11 drag');
    const f=await fixture(ctx,430,325);
    try{
        const [x,y]=center(more);
        f.win.move_frame(true,x-180,y-71);
        await pause(640);
        await send([x,y]);
        const hits=await snap('covered',f.actor);
        check(!tasks.editor.visible && hits===1,'covered button click reaches client only');
        f.win.move_frame(true,Main.layoutManager.primaryMonitor.width-455,140);
        await pause(400);
        await toggleEditor();
        const after=await snap('exposed',f.actor);
        check(tasks.editor.visible && after===hits,'exposed region is reactive again');
        await toggleEditor();
    }finally{
        await f.close();
    }
    await toggleEditor();
    await snap('closed');
    check(tasks.editor.visible,'widget still interactive after destroying window');
}
