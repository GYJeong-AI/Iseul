// Native screenshot of one interactive card. Repeat without any changes,
// invalidate just its backing texture, then compare to direct paint.
import Clutter from 'gi://Clutter';
import {devices,normal} from './devices.js';
export async function exercise(ctx) {
    const {s,entries,ext,rect,pause,check,shot,save}=ctx;
    const io=devices(ctx);
    await io.move(530,560,115);
    await normal(ctx);
    s.set_boolean('music-visible',true);
    s.set_string('ui-language','ko');
    s.set_strv('linked-appearance',[]);
    for(const name of [...ctx.ids,'music']){
        s.set_int(name+'-glass-blur',24);
        s.set_int(name+'-glass-radius',24);
        s.set_double(name+'-glass-tint',.16);
    }
    ctx.setWallpaper('stripes.png');
    await pause(1050);
    const board=ext.board;
    const entry=entries().get('todo');
    const more=ctx.reference?entry.tile.add:entry.tile.edit;
    const {actor}=entry.surface;
    const log=[];
    const capture=async label=>{
        const box=rect(actor);
        log.push({label,box,hover:more.hover,redirect:actor.get_offscreen_redirect()});
        save('pairs',log);
        await shot(label+'-first',box);
        await pause(220);
        await shot(label+'-idle',box);
        actor.queue_redraw();
        await pause(120);
        await shot(label+'-repaint',box);
        actor.set_offscreen_redirect(entry.redirect);
        global.stage.queue_redraw();
        await pause(150);
        await shot(label+'-direct',box);
        board.refreshCache(board.adapter.getMonitors());
        global.stage.queue_redraw();
        await pause(140);
        await shot(label+'-restored',box);
    };
    try{
        for(const mode of ['dark','light']){
            s.set_string('theme-style','classic');
            s.set_string('theme-color-mode',mode==='dark'?'light':'dark');
            await pause(650);
            s.set_string('theme-style','liquid');
            s.set_string('theme-color-mode',mode);
            await pause(600);
            await capture(mode+'-plate');
            await io.move(...io.point(more),390);
            check(more.hover,mode+' hover');
            await capture(mode+'-over');
            await io.move(530,560,410);
            check(!more.hover,mode+' leave');
            await capture(mode+'-leave');
        }
        check(actor.get_offscreen_redirect()===Clutter.OffscreenRedirect.ALWAYS,'cache active');
    }finally{io.close();}
}
