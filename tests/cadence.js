// Frame pacing during *active* motion. No screenshots, no forced redrawing.
// Signals from the real private Mutter stage. Input is synthetic. Never touch
// the user's volume, network, accounts, active apps or desktop preferences.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Clutter from 'gi://Clutter';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {normal,devices,now} from './devices.js';
import {addControls} from './controls.js';
import {showLevel} from './osd_scene.js';
import {privateBanners} from './banner_scene.js';
import {refresh} from './refresh.js';

export async function exercise(ctx) {
    const {ext,check,pause,until,s,entries,actor,save}=ctx;
    const io=devices(ctx);
    await io.move(450,430,220);
    await io.move(670,735,340);
    await normal(ctx);
    const hz=await refresh(ctx);
    const dark=GLib.getenv('DWN_NAMES')!=='1';
    s.set_string('ui-language','ko');
    s.set_string('theme-color-mode',dark?'dark':'light');
    s.set_boolean('motion-enabled',true);
    s.set_boolean('layout-locked',false);
    s.set_int('drag-hold-ms',350);
    s.set_boolean('music-visible',true);
    const pref=new Gio.Settings({schema_id:'org.gnome.shell.extensions.dash-to-dock'});
    pref.set_string('dock-position','RIGHT');
    await pause(1200);
    const rows=[];
    let tracked=null;
    const bounds=a=>[...a.get_transformed_position(),...a.get_transformed_size(),a.get_paint_opacity()];
    const record=async (name,read,act,duration=400)=>{
        const events=[],alignment=[],initial=read();
        const start=now();
        let begin=0;
        const before=global.stage.connect('before-paint',()=>{begin=now();});
        const after=global.stage.connect('after-paint',()=>{
            const t=now();
            events.push([(t-start)/1000,begin?(t-begin)/1000:null,...read()]);
            if(tracked) {
                const box=tracked.box;
                const glass=ext.panel.polish.menus.get(tracked)?.surface?.actor;
                if(box.mapped||glass?.mapped)alignment.push([events.length-1,
                    box.mapped?bounds(box):null,glass?.mapped?bounds(glass):null,tracked.isOpen]);
            }
        });
        try{
            await act();
            await pause(duration);
        }finally{
            global.stage.disconnect(before);
            global.stage.disconnect(after);
        }
        const final=read();
        rows.push({name,initial,final,events,alignment,startMs:start/1000,span:(now()-start)/1000});
        save('cadence',{hz,dark,rows});
        return rows.at(-1);
    };
    const rounds=GLib.getenv('DWN_DETAIL')?1:Number(GLib.getenv('DWN_ROUNDS')||3);
    const at=(x,y)=>io.pointer.notify_absolute_motion(now(),Math.round(x),Math.round(y));
    const away=()=>at(712,809);
    const button=(pressed)=>io.button(pressed);
    const move=widget=>()=>at(...io.point(widget));
    const keyboard=sym=>()=>io.key(sym);
    const dock=()=>ext.dock.entries.values().next().value.native;
    const app=await until(()=>dock().dash.getAppIcons().find(i=>i.mapped&&i.app?.get_id()&&i.icon),'dock icon');
    const zoom=()=>[app.icon.scale_x,app.icon.scale_y];
    const cal=entries().get('calendar');
    const reaction=()=>[cal.surface.reaction?.current.value??-1];
    const header=cal.tile.title;
    const pop=addControls(ctx);
    try{
        for(let i=0;i<rounds;i++) {
            await record('dock-icon-in',zoom,move(app),360);
            check(app.hover,'hover tracked by dock');
            await record('dock-icon-out',zoom,away,300);
            check(!app.hover&&Math.abs(app.icon.scale_x-1)<.005,'hover returned');
            await record('widget-in',reaction,move(header),410);
            await record('widget-press',reaction,()=>button(true),168);
            await record('widget-release',reaction,()=>button(false),395);
            await record('widget-out',reaction,away,430);
            check(!cal.drag.active&&!cal.drag._pending,'press cancelled before hold');
        }
        for(let i=0;i<rounds;i++) {
            const card=actor('calendar');
            const xy=()=>[card.x,card.y];
            const [x,y]=io.point(header),[ox,oy]=xy();
            await io.move(x,y,210);button(true);
            await pause(480);
            check(cal.drag.active,'widget captured');
            await record('drag',xy,async()=>{
                const start=now();
                for(let k=1;k<=100;k++){
                    const dt=1000/hz*k-(now()-start)/1000;
                    await pause(Math.max(1,Math.round(dt)));
                    at(x+k*2,y+120-115*Math.cos(k*Math.PI/50));
                }
            },100);
            check(card.x===ox+200 && card.y===oy+5,'drag final coordinates');
            button(false);
            await pause(280);
            check(!cal.drag.active,'drag released');
            await record('reflow',xy,()=>s.set_string('positions','{}'),590);
            check(card.x===ox&&card.y===oy,'restore layout');
            away();await pause(200);
        }
        for(const [tag,item] of [['quick',Main.panel.statusArea.quickSettings],['date',Main.panel.statusArea.dateMenu]]) {
            const menu=tracked=item.menu;
            const state=()=>menu.actor.mapped?[menu.box.scale_x,menu.box.scale_y,menu.actor.get_paint_opacity(),
                menu._boxPointer.scale_x,menu._boxPointer.scale_y,menu._boxPointer.get_paint_opacity(),menu.actor.scale_x,menu.actor.scale_y]:[0,0,0,0,0,0,0,0];
            for(let i=0;i<rounds;i++){
                await io.move(...io.point(item),160);
                await record(tag+'-open',state,async()=>{button(true);await pause(38);button(false);},397);
                check(menu.isOpen&&state()[2]===255,'fully open '+tag);
                if(tag==='quick') {
                    const sub=pop.wifi.menu;
                    const subState=()=>sub.box.mapped?[sub.box.scale_x,sub.box.scale_y,sub.box.get_paint_opacity(),
                        sub.box.get_transformed_size()[1],sub.actor?.height??0]:[0,0,0,0,0];
                    await record('submenu-open',subState,()=>io.click(pop.wifi._menuButton),370);
                    check(sub.isOpen,'submenu visible');
                    await record('submenu-close',subState,()=>sub.close(true),430);
                    check(!sub.isOpen,'submenu closed');
                    const slider=pop.volume.slider;
                    const [x,y,w,h]=ctx.rect(slider);
                    await io.move(x+Math.round(w*.18),y+Math.round(h*.5),160);
                    const value=()=>[slider.value];
                    button(true);
                    await pause(170);
                    await record('slider',value,async()=>{
                        const start=now();
                        for(let k=1;k<=95;k++){
                            const dt=1000/hz*k-(now()-start)/1000;
                            await pause(Math.max(1,Math.round(dt)));
                            at(x+w*(.18+.64*k/95),y+h*.5);
                        }
                    },60);
                    button(false);
                    await pause(350);
                    check(slider.value>.70,'slider reached new level');
                }
                await record(tag+'-close',state,keyboard(Clutter.KEY_Escape),355);
                check(!menu.isOpen&&!menu.actor.mapped,'closed '+tag);
            }
        }
        away();await pause(300);
        tracked=null;
        const todo=entries().get('todo').tile;
        const task=()=>todo.menu?.actor?.mapped?[todo.menu.box.scale_x,todo.menu.box.scale_y,
            todo.menu.actor.get_paint_opacity(),todo.menu.box.get_transformed_position()[1]]:[0,0,0,0];
        for(let i=0;!ctx.reference&&i<rounds;i++){
            await io.move(...io.point(todo.edit),120);
            await record('tasks-open',task,async()=>{button(true);await pause(50);button(false);},355);
            check(todo.menu?.isOpen,'task menu open');
            await record('tasks-close',task,keyboard(Clutter.KEY_Escape),332);
            check(!todo.menu.isOpen,'task menu dismissed');
        }
        away();
        const osd=Main.osdWindowManager._osdWindows[Main.layoutManager.primaryIndex];
        const level=()=>osd.mapped?[osd.opacity,osd._level.value]:[0,0];
        for(let i=0;i<rounds;i++) {
            await record('osd-in',level,()=>showLevel(osd,.28),300);
            await record('osd-level',level,()=>showLevel(osd,.82),280);
            check(osd.mapped && osd._level.value>.78,'OSD updated');
            await record('osd-out',level,()=>osd.cancel(),400);
            await until(()=>!osd.mapped,'OSD exited');
        }
        const {send,tray,cleanup}=privateBanners(ctx);
        const top=()=>tray._banner?.mapped?[tray._banner.get_transformed_position()[1],tray._banner.get_paint_opacity(),
            tray._banner.get_transformed_size()[0]]:[-1,0,0];
        try{
            for(let i=0;i<rounds;i++){
                let note;
                await record('banner-in',top,()=>{note=send('Test '+i);},535);
                check(tray._notification===note && tray._banner?.mapped,'banner visible');
                await record('banner-out',top,()=>tray._expireNotification(),480);
                await until(()=>!tray._banner,'banner exited');
                note.destroy();
            }
        }finally{cleanup();}
        pref.set_boolean('dock-fixed',false);
        pref.set_boolean('autohide',true);
        await pause(1100);
        const track=dock();
        track._hide();
        await pause(640);
        const slide=()=>[track._slider.slide_x];
        for(let i=0;i<rounds;i++){
            await record('dock-in',slide,()=>track._show(),556);
            check(slide()[0]>.98,'dock revealed');
            await record('dock-out',slide,()=>track._hide(),556);
            check(slide()[0]<.02,'dock hidden');
        }
        await record('dock-reverse',slide,async()=>{
            track._show();await pause(88);
            track._hide();await pause(73);
            track._show();
        },650);
        check(slide()[0]>.98,'dock interrupted and restored');
    }finally{
        io.close();
        pop.menu.close(false);
        pop.destroy();
    }
}
