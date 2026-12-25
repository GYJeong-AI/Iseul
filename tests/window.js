import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {launch} from './studio.js';
export async function fixture(ctx,width=660,height=410,mode='') {
    const command=['xrgb','swap'].includes(mode) ? [GLib.getenv('DWN_SOURCE')+'/build/wayland-test/client'] : ['/usr/bin/python3','-B',GLib.getenv('DWN_SOURCE')+'/tests/window.py',String(width),String(height)];
    if(mode)command.push(mode);
    if(ctx.scenario==='fixture_media' && GLib.getenv('DWN_DETAIL'))
        command.unshift('/usr/bin/env','WAYLAND_DEBUG=client');
    const child=launch(ctx,command,['browser','movie'].includes(mode)?mode+'.log':'fixture.log');
    let stopped=false;
    const pid=Number(child.get_identifier());
    child.wait_async(null,()=>{stopped=true;});
    const actor=await ctx.until(()=>stopped||global.get_window_actors().find(a=>a.mapped &&
        a.get_meta_window().get_pid()===pid),'wayland fixture');
    ctx.check(!stopped,'fixture alive');
    await ctx.pause(520);
    const win=actor.get_meta_window();
    const {x,y,width:mw,height:mh}=Main.layoutManager.primaryMonitor;
    const position=(left,top)=>{
        const [ox,oy]=actor.get_position();
        actor.set_translation(left-ox,top-oy,0);
    };
    const close=async()=>{
        if(stopped) { ctx.check(child.get_successful(),'already exited '+mode);return; }
        win.delete(global.display.get_current_time_roundtrip?.() || (Math.floor(GLib.get_monotonic_time()/1000)>>>0) || 1);
        await ctx.until(()=>stopped,'fixture exited');
        const status=child.get_if_signaled()?'signal '+child.get_term_sig():'status '+child.get_exit_status();
        ctx.check(child.get_successful(),'clean fixture exit '+mode+' '+status);
        await ctx.pause(300);
    };
    return {child,pid,actor,win,x,y,width:mw,height:mh,position,close};
}
