// Distinguish initialisation, dispatch, paint and repeated use on a new
// private compositor. Exercise only an unbound test slider. No screen grabs.
import GLib from 'gi://GLib';
import Clutter from 'gi://Clutter';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {devices,normal,now} from './devices.js';
import {refresh} from './refresh.js';
import {meta} from './performance.js';
import {addControls} from './controls.js';

export async function exercise(ctx){
    const {ext,dir,pause,check,save,until,rect,s}=ctx;
    if(!GLib.get_user_data_dir().startsWith(dir+'/'))throw Error('Private session required');
    const io=devices(ctx);
    const control=Main.panel.statusArea.quickSettings;
    const menu=control.menu;
    const start=()=>now()/1000;
    const open=[],drag=[];
    let event=null,active=null,began,fixtures;
    const handlers=[];
    const on=(a,k,fn)=>handlers.push([a,a.connect(k,fn)]);
    await io.move(412,523,290);
    await io.move(680,652,330);
    await normal(ctx);
    const hz=await refresh(ctx);
    check(hz===120,'active rate');
    const plate=ext.panel.polish.menus.get(menu)??ext.panel.popups.find(p=>p.menu===menu);
    check(!menu.isOpen&&plate&&!plate.surface,'fresh menu');
    s.set_string('theme-style','liquid');
    s.set_boolean('motion-enabled',true);
    s.set_string('theme-color-mode','dark');
    await pause(550);
    const original=plate.open;
    const experiment=Boolean(GLib.getenv('DWN_DETAIL'));
    const prepare=experiment&&Boolean(GLib.getenv('DWN_DENSE'));
    const position=plate.position;
    let preparationMs=0,inside=false;
    if(experiment)plate.position=function(...args){
        if(!event?.enter||event.returned||inside)return position.apply(this,args);
        const t=start();
        inside=true;
        try{return position.apply(this,args);}
        finally{inside=false;event.positionMs=(event.positionMs??0)+start()-t;}
    };
    plate.open=function(...args){
        if(!event)return original.apply(this,args);
        event.enter=start();
        try{return original.apply(this,args);}
        finally{event.returned=start();}
    };
    try{
        on(global.stage,'captured-event',(_stage,e)=>{
            if(event&&!event.dispatch&&e.type()===Clutter.EventType.BUTTON_PRESS)event.dispatch=start();
            return Clutter.EVENT_PROPAGATE;
        });
        on(menu,'open-state-changed',(_m,state)=>{
            if(state&&event)event.opened=start();
        });
        on(global.stage,'before-paint',()=>{began=start();});
        on(global.stage,'after-paint',()=>{
            const at=start();
            if(event&&event.dispatch&&menu.isOpen&&menu.actor.mapped&&menu.actor.get_paint_opacity()>0){
                if(!event.visible){
                    event.began=began;event.visible=at;
                    event.opacity=menu.box.get_paint_opacity();
                }
                if(!event.content&&menu.box.mapped&&menu.box.get_paint_opacity()>0)event.content=at;
            }
            if(active)active.paints.push([at,at-began,fixtures.volume.slider.value]);
        });
        if(experiment){
            const entered=start();
            await io.move(...io.point(control),152);
            if(prepare){
                const t=start();
                plate.open();
                preparationMs=start()-t;
            }
            await pause(Math.max(1,Math.round(550-(start()-entered))));
            check(!menu.isOpen&&(!prepare||(!plate.surface.actor.visible&&!plate.surface.view)),
                'dormant surface with no retained scene');
        } else await io.move(...io.point(control),550);
        for(let i=0;i<(experiment?3:8);i++){
            event={t:start()};
            open.push(event);
            io.button(true);
            await pause(55);
            io.button(false);
            await until(()=>event.content,'first visible content');
            await pause(228);
            check(menu.isOpen&&menu.actor.mapped&&event.opened&&event.enter&&event.returned,'menu settled '+i);
            event=null;
            await io.key(Clutter.KEY_Escape);
            await until(()=>!menu.isOpen,'Escape closes');
            await pause(240);
        }
        if(experiment){
            save('preparation',{hz,open,preparationMs,prepare});
            return;
        }
        save('menu-stages',{hz,open});
        fixtures=addControls(ctx);
        menu.open(true);
        await pause(860);
        const slider=fixtures.volume.slider;
        const [x,y,w,h]=rect(slider);
        const path=k=>Math.round(x+w*(.5-.27*Math.cos(k*Math.PI/60)));
        const middle=Math.round(y+h*.5);
        let presses=0,ends=0;
        on(slider,'drag-begin',()=>presses++);
        on(slider,'drag-end',()=>ends++);
        for(let i=0;i<3;i++){
            await io.move(path(0),middle,195);
            io.button(true);
            await pause(412);
            const before=meta('self').ticks;
            const sample=active={t:start(),events:[],paints:[]};
            for(let k=1;k<=240;k++){
                await pause(Math.max(1,Math.round(1000*k/hz-(start()-sample.t))));
                sample.events.push(start());
                io.pointer.notify_absolute_motion(now(),path(k),middle);
            }
            await pause(24);
            active=null;
            sample.end=start();
            sample.shellMs=1000*(meta('self').ticks-before);
            drag.push(sample);
            io.button(false);
            await pause(370);
            const values=sample.paints.map(p=>p[2]);
            check(Math.min(...values)<.29&&Math.max(...values)>.71&&slider.value<.29,'slider returned '+i);
            check(presses===i+1&&ends===presses,'one gesture '+i);
            save('swings',{hz,drag});
        }
    }finally{
        plate.open=original;
        if(experiment)plate.position=position;
        for(const [a,id] of handlers)a.disconnect(id);
        io.close();
        menu.close(false);
        fixtures?.destroy();
    }
}
