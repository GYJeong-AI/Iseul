// New and installed Next run identical timed inputs without recording/reading pixels.
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {addControls} from './controls.js';
import {devices,now} from './devices.js';
import {showLevel} from './osd_scene.js';
import {fixture} from './window.js';
export {exercise} from './performance.js';

export async function profile(ctx,measure) {
    const {s,ext,check,until,pause,rect,save}=ctx;
    const io=devices(ctx);
    const meta={};
    const desktop=Main.layoutManager.primaryMonitor;
    const dock=new Gio.Settings({schema_id:'org.gnome.shell.extensions.dash-to-dock'});
    dock.set_string('dock-position','RIGHT');
    s.set_string('glass-quality','balanced');
    s.set_strv('linked-appearance',[]);
    s.set_string('theme-color-mode','dark');
    s.set_string('app-color-mode','dark');
    s.set_boolean('music-visible',true);
    s.set_int('topbar-glass-blur',24);
    s.set_double('topbar-glass-tint',0);
    s.set_int('topbar-notification-transparency',0);
    s.set_boolean('safe-backdrop',false);
    for(const key of ['cpu','gpu','vram','ram'])s.set_boolean('topbar-show-'+key,true);
    await pause(1360);
    const top=ext.panel.segments.at(-1).surface;
    const osd=Main.osdWindowManager._osdWindows[Main.layoutManager.primaryIndex];
    const plate=()=>ext.panel.polish.cards.get(osd._hbox)?.surface;
    const views=()=>top.view?.scene.views.size??0;
    const date=Main.panel.statusArea.dateMenu.menu;
    const a=addControls(ctx);
    const rate=(dt,fn)=>{
        let last=-1;
        return t=>{
            const step=Math.floor(t/dt);
            if(last===step)return false;
            last=step;
            fn(step,t);
            return true;
        };
    };
    const status=()=>({count:ctx.entries().size,views:views(),clients:plate()?.view?.sources?.size??0,
        source:plate()?.source,op:osd.opacity});
    await pause(710);
    meta.initial=status();
    check(meta.initial.count===7,'all widgets on');
    const indicators=async name=>{
        const start=status();
        let peak=0;
        const run=await measure(name,4900,rate(100,i=>{
            showLevel(osd,.5+.39*Math.sin(i*.32),i>=24);
            peak=Math.max(peak,plate()?.view?.sources?.size??0);
        }));
        const end=status();
        osd.cancel();
        await until(()=>!osd.mapped&&!plate().view,'plates released');
        meta[name]={peak,start,end,hidden:status()};
        check(run.requests.length>=40,'level updates '+name);
    };
    try {
        await measure('seven-idle',6400);
        await indicators('osd-wall');
        const tile=await fixture(ctx,805,384);
        const left=Math.round((desktop.width-805)/2),y=desktop.height-324;
        tile.position(left,y);
        await pause(610);
        await indicators('osd-app');
        const move=t=>tile.position(left+Math.round(137*Math.cos(t*Math.PI/507)),y);
        let last=-1;
        await measure('osd-moving',5300,t=>{
            const slot=Math.floor(t/136);
            if(slot!==last){last=slot;showLevel(osd,.48+.18*Math.sin(t/420),slot>=20);}
            move(t);
        });
        osd.cancel();
        await until(()=>!osd.mapped&&!plate().view,'OSD fully idle');
        await pause(450);
        await measure('after-dismissal',4200);
        const {privateBanners}=await import('./banner_scene.js');
        const {send,tray,cleanup}=privateBanners(ctx);
        try {
            tile.position(left,desktop.y+8);
            await pause(495);
            const base=views();
            for(const name of ['banner-still','banner-motion']){
                const note=send();
                const card=await until(()=>tray._notification===note&&ext.panel.polish.cards.get(tray._banner),'banner ready');
                await pause(460);
                const screen=card.surface.source;
                const run=await measure(name,2540,name==='banner-motion'?
                    t=>tile.position(left+Math.round(104*Math.cos(t*Math.PI/507)),desktop.y+8):null);
                check(tray._notification===note && tray._banner?.mapped,'banner resident '+name);
                meta[name]={screen,tags:run.requests.length};
                tray._expireNotification();
                await until(()=>card.surface._disposed&&!card.surface.view,'banner dismissed');
                note.destroy();
                await pause(160);
            }
            let notes=[];
            await measure('banner-cycle',5900,rate(484,i=>{
                if(i%2){tray._expireNotification();return;}
                notes.push(send('Review '+(i+1)));
            }));
            if(tray._banner)tray._expireNotification();
            await until(()=>!tray._banner,'native queue cleared');
            notes.forEach(n=>n.destroy());
            await pause(455);
            check(views()===base,'no left-over notification view');
            await measure('banner-dismissed',3400);
        } finally {cleanup();}
        tile.actor.set_translation(0,0,0);
        tile.win.move_frame(true,left,152);
        await pause(390);
        const box=tile.win.get_frame_rect();
        await measure('window-resize',4200,rate(32,(i,t)=>{
            const w=Math.round(67*Math.sin(t/266));
            tile.win.move_resize_frame(true,left-w,152,box.width+w,box.height+Math.round(150+135*Math.sin(t/335)));
        }));
        await tile.close();
        await pause(405);
        for(const [name,popup] of [['panel-quick',a.menu],['panel-date',date]]){
            await measure(name,5250,rate(432,i=>{if(i%2)popup.close(true);else popup.open(true);}));
            popup.close(false);
            await pause(390);
        }
        a.menu.open(true);
        await pause(630);
        const slider=a.volume.slider;
        const [x0,y0,w,h]=rect(slider);
        meta.slider=[x0,y0,w,h];
        const x=t=>Math.round(x0+w*(.5-.27*Math.cos(t/233)));
        const center=Math.round(y0+h/2);
        let starts=0,ends=0;
        slider.connect('drag-begin',()=>starts++);
        slider.connect('drag-end',()=>ends++);
        await io.move(x(0),center,126);
        io.button(true);
        await pause(120);
        await measure('volume-drag',4560,t=>{io.pointer.notify_absolute_motion(now(),x(t),center);});
        io.button(false);
        await pause(520);
        check(starts===1 && ends===1,'single native gesture');
        await io.move(...io.point(a.other),121);
        await measure('quick-toggle',4290,rate(130,i=>io.button(i%2===0)));
        io.close();
        a.menu.close(false);
        await pause(430);
        const browser=await fixture(ctx,781,493,'browser');
        await until(()=>browser.win.get_title()==='Local WebKit','browser ready',14500);
        browser.position(left+26,desktop.height-463);
        await pause(930);
        await measure('browser',4250);
        await indicators('osd-browser');
        await browser.close();
        const movie=await fixture(ctx,783,494,'movie');
        await until(()=>movie.win.get_title()?.startsWith('Frame '),'movie ready',14000);
        movie.position(left+28,desktop.height-444);
        await pause(510);
        await measure('movie',4300);
        await indicators('osd-movie');
        await movie.close();
        meta.final=status();
        save('workload',meta);
        check(!plate().view&&views()===meta.initial.views,'scene count returned to baseline');
    } finally {
        osd.cancel();
        io.close();
        a.menu.close(false);
        a.destroy();
    }
}
