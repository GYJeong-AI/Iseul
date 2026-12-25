// Paired screenshots of the same drawn content. The additional capture with
// forced direct painting is a test-only control. Never edit production prefs.
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import {devices,normal} from './devices.js';
export async function exercise(ctx) {
    const {s,ids,entries,actor,ext,rect,pause,check,shot,save}=ctx;
    const io=devices(ctx);
    await io.move(530,560,115);
    await normal(ctx);
    s.set_boolean('music-visible',true);
    s.set_string('ui-language','ko');
    s.set_strv('linked-appearance',[]);
    const active=[...ids,'music'];
    for(const name of active){
        s.set_int(name+'-glass-blur',24);
        s.set_int(name+'-glass-radius',24);
        s.set_double(name+'-glass-tint',.16);
    }
    await pause(850);
    const board=ext.board;
    const monitors=board.adapter.getMonitors();
    const [display]=monitors;
    const scale=Number(GLib.getenv('DWN_LOGICAL_SCALE')||1);
    const integral=Number.isInteger(scale);
    check(Math.abs(display.pixelScale-scale)<.025,'monitor API has correct scale');
    const enabled=id=>actor(id).get_offscreen_redirect()===Clutter.OffscreenRedirect.ALWAYS;
    const current=()=>Object.fromEntries(active.map(id=>[id,rect(actor(id))]));
    const log={scale,monitors,frames:[]};
    const pauseSample=[];
    await pause(290);
    // Freeze numerical changes for pairs only. Other tests cover actual rates.
    for(const id of ['storage','network']){
        const {tile}=entries().get(id);
        pauseSample.push([tile,tile.render]);
        tile.render=()=>{};
    }
    try {
        for(const image of ['stripes','scene']){
            ctx.setWallpaper(image+'.png');
            await pause(740);
            for(const style of ['classic','liquid'])for(const brightness of ['light','dark']){
                s.set_string('theme-style',style);
                s.set_string('theme-color-mode',brightness);
                await pause(540);
                const name=image+'-'+style+'-'+brightness;
                const dimensions=current();
                const modes=active.map(enabled);
                log.frames.push({name,dimensions,modes});
                save('fidelity',log);
                check(modes.every(on=>on===(integral && style==='liquid')),name+' cache eligibility');
                await shot(name+'-production');
                for(const entry of entries().values())entry.surface.actor.set_offscreen_redirect(entry.redirect);
                global.stage.queue_redraw();
                await pause(125);
                await shot(name+'-direct');
                check(active.every(id=>!enabled(id)),name+' direct comparison');
                check(JSON.stringify(current())===JSON.stringify(dimensions),name+' fixed geometry');
                board.refreshCache(board.adapter.getMonitors());
                global.stage.queue_redraw();
                await pause(140);
                await shot(name+'-restored');
            }
        }
        s.set_int('calendar-transparency',38);
        await pause(300);
        check(!enabled('calendar'),'no double blending at reduced opacity');
        s.set_int('calendar-transparency',0);
        await pause(310);
        check(enabled('calendar')===integral,'full-opacity policy restored');
        const title=entries().get('calendar').tile.title;
        await io.move(...io.point(title),135);
        io.button(true);
        await pause(s.get_int('drag-hold-ms')+165);
        check(entries().get('calendar').drag.active && !enabled('calendar'),'active drag is direct');
        io.button(false);
        await pause(380);
        check(!entries().get('calendar').drag.active&&enabled('calendar')===integral,'restore redirection after drag');
        ctx.setWallpaper('video.webm','live');
        await ctx.until(()=>ext.wallpaper?._renderer?.frameCount>4 && ext.wallpaper._job,'live wallpaper',11500);
        check(active.every(id=>!enabled(id)),'no extra live buffers');
        ctx.setWallpaper('scene.png');
        await pause(940);
        check(active.every(id=>enabled(id)===integral),'restored after live playback');
    }finally{
        for(const [tile,render] of pauseSample)tile.render=render;
        io.close();
    }
}
