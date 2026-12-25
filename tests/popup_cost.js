// Diagnostics only. Count repeated work and after-paint position errors within
// a single disposable Shell, without bypassing any render path in the product.
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as BoxPointer from 'resource:///org/gnome/shell/ui/boxpointer.js';
import {addControls} from './controls.js';
import {devices,now} from './devices.js';
import {showLevel} from './osd_scene.js';
import {fixture} from './window.js';
export {exercise} from './performance.js';
export async function profile(ctx,measure) {
    const {s,ext,pause,until,check,save,rect}=ctx;
    s.set_string('theme-color-mode','dark');
    s.set_string('theme-style','liquid');
    s.set_boolean('motion-enabled',true);
    s.set_boolean('safe-backdrop',false);
    s.set_int('topbar-glass-blur',24);
    if(GLib.getenv('DWN_DENSE')) {
        const {compare}=await import('./popup_filters.js');
        return compare(ctx,measure);
    }
    const io=devices(ctx);
    const a=addControls(ctx);
    const osd=Main.osdWindowManager._osdWindows[Main.layoutManager.primaryIndex];
    await pause(540);
    const report={};
    const run=async(name,card,act,menu=null)=>{
        const surface=card.surface;
        const rows=report[name]={};
        const reset=[];
        let errors=0,frames=0,greatest=0,opa=0;
        const watch=(owner,key)=>{
            if(!owner||typeof owner[key]!=='function')return;
            const times=rows[key]=[];
            const orig=owner[key];
            const wrapped=function(...args){
                const t=GLib.get_monotonic_time();
                try{return orig.apply(this,args);}
                finally{times.push(GLib.get_monotonic_time()-t);}
            };
            owner[key]=wrapped;
            reset.push(()=>{if(owner[key]===wrapped)owner[key]=orig;});
        };
        for(const f of ['position','follow','syncOpacity'])watch(card,f);
        for(const f of ['_geometry','_refresh','allocateAt'])watch(surface,f);
        watch(surface.view,'update');
        const hook=global.stage.connect('after-paint',()=>{
            if(!menu)return;
            const box=menu.box,glass=surface.actor;
            if(!box.mapped || box.get_paint_opacity()<1)return;
            frames++;
            if(!glass.mapped){errors++;return;}
            const sample=a=>[...a.get_transformed_position(),...a.get_transformed_size()];
            const b=sample(box),g=sample(glass);
            const delta=Math.max(...b.map((v,i)=>Math.abs(v-g[i])));
            greatest=Math.max(delta,greatest);
            opa=Math.max(opa,Math.abs(box.get_paint_opacity()-glass.get_paint_opacity()));
            if(delta>1)errors++;
        });
        try{
            const trace=await measure(name,4780,act);
            rows.paints=trace.paint.length;
            Object.assign(rows,{frames,errors,greatest,opa});
            save('render-cost',report);
            check(!errors&&opa<2,'position and opacity '+name);
        }finally{
            global.stage.disconnect(hook);
            for(const stop of reset)stop();
        }
    };
    try{
        for(const [label,menu] of [['quick',a.menu],['date',Main.panel.statusArea.dateMenu.menu]]){
            menu.open(BoxPointer.PopupAnimation.FULL);
            await pause(700);
            const card=ext.panel.polish.menus.get(menu);
            check(card.surface.actor.mapped,'menu ready');
            let last=-1;
            await run(label,card,t=>{
                const id=Math.floor(t/395);
                if(last===id)return false;
                last=id;
                if(id%2)menu.open(BoxPointer.PopupAnimation.FULL);
                else menu.close(BoxPointer.PopupAnimation.FULL);
                return true;
            },menu);
            menu.close(false);
            await pause(525);
        }
        const tile=await fixture(ctx,809,384);
        tile.position(315,570);
        await pause(600);
        showLevel(osd,.5);
        await pause(230);
        const plate=ext.panel.polish.cards.get(osd._hbox);
        for(const moving of [false,true]){
            let last=-1;
            await run(moving?'moving':'level',plate,t=>{
                if(moving)tile.position(315+Math.round(90*Math.sin(t/150)),570);
                const k=Math.floor(t/100);
                if(last===k)return moving;
                showLevel(osd,.5+.35*Math.sin(k*.34));
                last=k;
                return true;
            });
        }
        osd.cancel();
        await until(()=>!osd.mapped,'osd idle');
        await tile.close();
    }finally{io.close();a.menu.close(false);a.destroy();}
}
