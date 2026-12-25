// Only the isolated Wayland stage. No screen or microphone from the login session.
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import Clutter from 'gi://Clutter';
import GObject from 'gi://GObject';
import {maximize} from './esr.js';
import {record} from './recording.js';
import {privateBanners} from './banner_scene.js';
import {showLevel} from './osd_scene.js';

export async function exercise(ctx,win,actor) {
    const {io,pause,check,until,ext,results}=ctx;
    const ctrl=Clutter.KEY_Control_L;
    const osd=Main.osdWindowManager._osdWindows[Main.layoutManager.primaryIndex];
    const level=()=>ext.panel.polish.cards.get(osd._hbox)?.surface;
    const foreground=()=>actor.get_children().find(c=>GObject.type_name_from_instance(c)==='MetaSurfaceContainerActorWayland');
    const title=()=>win.get_title()?.includes(ctx.pageTitle);
    const bounds=()=>{
        const b=win.get_frame_rect();return [b.x,b.y,b.width,b.height];
    };
    const stats=()=>[...ext.panel.statements.values()].filter(v=>v.icon.mapped).map(v=>v.icon.text);
    const info=()=>{
        const sources=Array.from(ext.panel.segments.at(-1).surface.view?.scene.views??[],
            v=>v.sources.get(actor)?.clone?.get_source()).filter(Boolean);
        return {window:bounds(),transformed:ctx.rect(actor),blur:!!win.blur_actor?.mapped,
            readers:sources.length,root:sources.includes(actor),metrics:stats()};
    };
    const timeline=async (duration,frame)=>{
        const anim=new Clutter.Timeline({actor,duration});
        anim.connect('new-frame',(_t,t)=>frame(t/duration));
        try{await new Promise(done=>{anim.connect('completed',()=>done());anim.start();});}
        finally{anim.stop();}
    };
    const {send,tray,cleanup}=privateBanners(ctx);
    try{
        await record(ctx,async mark=>{
            const y=91+(results.binary.includes('dwn-firefox')?18:22);
            mark('hover-maximize');
            await io.move(1196,y,320);
            mark('press-maximize');
            io.button(true);
            try{await pause(166);}finally{mark('release-maximize');io.button(false);}
            await until(()=>bounds()[2]>1350,'clicked maximize');
            await io.move(814,471,750);
            mark('maximized-hold');
            await pause(550);
            mark('osd');
            for(let n=0;n<10;n++){
                showLevel(osd,.18+n*.07);
                await pause(95);
            }
            check(osd.mapped&&level()?.view?.sources.get(actor)?.drawable===foreground(),'OSD samples foreground only');
            osd.cancel();
            await until(()=>!osd.mapped&&!level()?.view,'OSD released');
            mark('banner');
            const item=send('Iseul');
            const card=await until(()=>tray._notification===item && ext.panel.polish.cards.get(tray._banner),'notification');
            await pause(1100);
            check(tray._banner?.mapped && card.surface.view?.sources.get(actor)?.drawable===foreground(),'banner samples foreground only');
            mark('dismiss');
            tray._expireNotification();
            await until(()=>card.surface._disposed&&!card.surface.view,'banner released');
            await pause(280);
            mark('restore');
            maximize(win,false);
            await until(()=>bounds()[2]===1072,'restore size');
            await pause(690);
            mark('open-tab');
            await io.key(Clutter.KEY_t,ctrl);
            await until(()=>!title(),'new tab opened');
            await pause(530);
            mark('switches');
            for(let n=0;n<9;n++){
                await io.key(n%2?Clutter.KEY_Page_Down:Clutter.KEY_Page_Up,ctrl);
                await until(()=>title()===(n%2===0),'tab '+n);
                await pause(80);
            }
            await io.key(Clutter.KEY_Page_Down,ctrl);
            await until(()=>!title(),'new tab focused');
            mark('close-tab');
            await io.key(Clutter.KEY_w,ctrl);
            await until(title,'restored original tab');
            await pause(480);
            mark('address');
            await io.key(Clutter.KEY_l,ctrl);
            await pause(510);
            await io.key(Clutter.KEY_Escape);
            await io.click([545,411]);
            mark('scroll-down');
            await io.key(Clutter.KEY_Page_Down);
            await pause(580);
            mark('scroll-up');
            await io.key(Clutter.KEY_Home,ctrl);
            await pause(410);
            mark('move');
            await timeline(1980,q=>win.move_frame(true,183+Math.round(139*Math.sin(2*Math.PI*q)),
                91-Math.round(53*Math.sin(4*Math.PI*q))));
            win.move_frame(true,183,91);
            await pause(280);
            mark('resize');
            for(let n=1;n<=16;n++) {
                const delta=Math.min(n,16-n);
                win.move_resize_frame(true,183,91,1072-23*delta,700-9*delta);
                await pause(60);
            }
            await until(()=>bounds()[2]===1072,'resized back');
            await pause(440);
            mark('under-panel');
            const [,oy]=actor.get_transformed_position();
            const shift=-Math.round(oy)-8;
            await timeline(530,q=>{actor.translation_y=shift*(.5-.5*Math.cos(q*Math.PI));});
            actor.translation_y=shift;
            await pause(500);
            const scene=info();
            check(scene.readers>0&&!scene.root&&scene.blur,'overlap uses foreground without root');
            mark('metrics-hold');
            await pause(2630);
            mark('leave-panel');
            await timeline(540,q=>{actor.translation_y=shift*(.5+.5*Math.cos(q*Math.PI));});
            actor.translation_y=0;
            await pause(530);
            mark('second-window');
            await io.key(Clutter.KEY_n,ctrl);
            const other=await until(()=>global.get_window_actors().find(a=>a.mapped&&a!==actor&&
                /firefox/i.test(a.get_meta_window()?.get_wm_class()??'')&&a.width>550),'new window');
            const w=other.get_meta_window();
            await until(()=>w.has_focus()&&w.blur_actor?.mapped,'second window with blur');
            w.move_frame(true,49,146);
            await pause(840);
            mark('close-window');
            await io.key(Clutter.KEY_w,ctrl);
            await until(()=>!global.get_window_actors().includes(other)&&win.has_focus(),'original focus');
            await pause(640);
            mark('settled');
            check(title()&&!!win.blur_actor?.mapped,'restored page with blur');
        },info);
    }finally{
        actor.translation_y=0;
        osd.cancel();
        cleanup();
    }
}
