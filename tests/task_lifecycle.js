// Close an open native menu by removing or rebuilding the whole owner.
// Exercise real grab cleanup, JS reachability and the next user click.
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import Clutter from 'gi://Clutter';
import System from 'system';
import {devices,normal} from './devices.js';
export async function exercise(ctx) {
    const {s,until,uuid,enable,check,pause,save}=ctx;
    const io=devices(ctx);
    const weak=[];
    const samples=[];
    let ext=ctx.ext;
    await io.move(534,560,260);
    await normal(ctx);
    s.set_string('ui-language','ko');
    s.set_boolean('theme-enabled',true);
    s.set_boolean('todo-visible',true);
    const locate=()=>ext.board?.entries?.get('todo')?.tile;
    const ready=async()=>{
        await until(()=>locate()?.available() && locate().edit.mapped,'interactive owner');
        await pause(540);
    };
    const probe=async step=>{
        await ready();
        const t=locate();
        const p=io.point(t.edit);
        const pick=global.stage.get_actor_at_pos(Clutter.PickMode.REACTIVE,...p);
        save('last-click',{step,p,hit:pick?.style_class,inside:pick===t.edit||t.edit.contains(pick),mapped:t.edit.mapped});
        await io.click(t.edit);
        if(!t.menu?.isOpen)await ctx.shot('inspect-'+step);
        await until(()=>t.menu?.isOpen && t.menu.actor.mapped,'task menu opens '+step);
        check(t.add.mapped && t.add.reactive,'active entry '+step);
        check(!t.undo.reactive && t.undo.opacity<180,'disabled undo '+step);
        check(!!global.stage.get_grab_actor(),'native grab '+step);
        if(step===0) {
            await io.key(Clutter.KEY_Escape);
            await until(()=>!t.menu.isOpen,'escaped');
            await io.click(t.edit);
            await until(()=>t.menu.isOpen,'reopened');
            await io.click([568,780]);
            await until(()=>!t.menu.isOpen,'outside click');
            await io.click(t.edit);
            await until(()=>t.menu.isOpen,'reopened again');
        }
        if(step%4===0){
            s.set_boolean('theme-enabled',false);
            await pause(145);
            await until(()=>!t.popup && !t.menu.isOpen && !global.stage.get_grab_actor(),'theme restoration closes menu');
            await pause(280);
            await io.click(t.edit);
            check(!t.popup && t.menu.isOpen,'native menu with theme off '+step);
            s.set_boolean('theme-enabled',true);
            await pause(210);
            check(!!t.popup && t.menu.isOpen,'add glass to open menu '+step);
        }
        weak.push([t,t.menu,t.popup,t.menu.actor,t.edit].map(x=>new WeakRef(x)));
        switch (step%3) {
            case 0:
                s.set_boolean('todo-visible',false);
                await until(()=>!locate(),'removed');
                s.set_boolean('todo-visible',true);
                break;
            case 1:
                s.set_string('ui-language',s.get_string('ui-language')==='ko'?'en':'ko');
                await until(()=>locate()!==t,'language changed');
                break;
            case 2:
                Main.extensionManager.disableExtension(uuid);
                await until(()=>!Main.extensionManager._extensionOrder.includes(uuid),'stopped');
                await pause(223);
                ext=await enable();
                break;
        }
        check(t.life.destroyed,'task owner disposed '+step);
        await until(()=>!global.stage.get_grab_actor(),'no stale grab');
        check(!ext.errors.size,'no extension errors '+step);
    };
    try {
        for(let i=0;i<12;i++){
            await probe(i);
            await pause(300);
            System.gc();await pause(137);System.gc();await pause(70);
            const live=weak.map(group=>group.map(r=>!!r.deref()));
            samples.push({i,live,grab:!!global.stage.get_grab_actor()});
            save('menu-lifecycle',samples);
        }
        await ready();
        await io.click(locate().edit);
        await until(()=>locate().menu?.isOpen,'final menu');
        // Wait for the native popup to accept input before exercising the
        // post-restart grab. Timing under rapid motion is covered separately.
        await until(()=>locate().add.mapped && locate().menu.box.scale_x===1 &&
            !locate().menu._boxPointer?._muteInput,'native menu accepts input');
        await pause(90);
        await io.click(locate().add);
        await until(()=>locate().editor.visible,'can enter a new task after restarts');
        await io.key(Clutter.KEY_Escape);
        check(!locate().editor.visible && !global.stage.get_grab_actor(),'no stuck focus after closing');
        await pause(540);
        System.gc();await pause(136);System.gc();await pause(90);
        const live=weak.map(group=>group.map(r=>!!r.deref()));
        samples.push({i:12,live,grab:!!global.stage.get_grab_actor()});
        save('menu-lifecycle',samples);
        check(!live.flat().some(Boolean),'no old task menu objects retained');
    } finally {locate()?.menu?.close(false);io.close();}
}
