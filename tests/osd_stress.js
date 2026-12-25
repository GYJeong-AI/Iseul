// Every tested card is the guest's native OSD, never a host level change.
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {showLevel} from './osd_scene.js';
import {devices,normal} from './devices.js';
import {fixture} from './window.js';
import System from 'system';
import {meta} from './performance.js';

export async function exercise(ctx) {
    const {pause,save,until,rect,s,ext,check,shot}=ctx;
    if(!GLib.getenv('DWN_LAB') || GLib.get_home_dir()!==ctx.dir+'/user')throw Error('isolated sessions only');
    const io=devices(ctx);
    await io.move(415,445,350);
    await normal(ctx);
    s.set_string('theme-color-mode','dark');
    const osd=Main.osdWindowManager._osdWindows[Main.layoutManager.primaryIndex];
    const surface=()=>ext.panel.polish.cards.get(osd._hbox)?.surface;
    const high=new Gio.Settings({schema_id:'org.gnome.desktop.a11y.interface'});
    const m=Main.layoutManager.primaryMonitor;
    const f=await fixture(ctx,680,318,'ocean');
    f.position(m.x+(m.width-680)/2,m.y+m.height-310);
    const trace={bad:[],samples:[],frames:0,weak:[],powers:[],releases:0};
    const refs=[];
    let n=0;
    const timer=global.stage.connect('after-paint',()=>{
        if(!osd.mapped || !osd.opacity || !osd._hbox.has_allocation())return;
        trace.frames++;
        const box=rect(osd._hbox),lens=surface().actor,plate=rect(lens);
        if(!lens.mapped || box.some((v,i)=>Math.abs(v-plate[i])>1) || plate[3]<1) {
            if(trace.bad.length<200)trace.bad.push({n,box,plate,opacity:osd.opacity,mapped:lens.mapped});
        }
    });
    const snapshot=async()=>{
        await pause(100);
        System.gc();await pause(90);System.gc();
        const panel=ext.panel.segments.at(-1).surface.view?.scene;
        trace.samples.push({n,memory:meta('self',true),alive:refs.filter(r=>r.deref()).length,
            views:panel?.views.size??0,osdChildren:osd.get_n_children()});
        save('stress',trace);
    };
    const rounds=Number(GLib.getenv('DWN_ROUNDS')||40);
    await snapshot();
    try {
        for(;n<rounds;n++){
            const stage=n%10;
            const hc=stage===7;
            if(hc!==St.Settings.get().high_contrast) {
                high.set_boolean('high-contrast',hc);
                await until(()=>St.Settings.get().high_contrast===hc,'high contrast applied');
            }
            s.set_boolean('motion-enabled',stage!==9);
            s.set_string('theme-style',stage===5?'classic':'liquid');
            s.set_string('theme-color-mode',stage===4?'light':'dark');
            s.set_boolean('safe-backdrop',stage===6);
            s.set_string('glass-quality',stage===8?'power-saving':'balanced');
            await pause(57);
            showLevel(osd,.72,!!(n%2));
            if(stage===1)osd.setLabel('Built-in Audio · 스피커');
            if(stage===2)osd.setLevel(null);
            if(stage===3)osd.setLabel('Microphone');
            await pause(150);
            if(surface()?.view)refs.push(new WeakRef(surface().view));
            if(n<10 && [1,2,7].includes(stage))await shot('osd-'+stage);
            if(stage===3) {
                osd.setLabel(null);
                await pause(88);
            }
            for(let i=0;i<3;i++){
                f.position(m.x+Math.round(m.width/2)-340+i*7,m.y+m.height-310);
                showLevel(osd,((n+i)%10)/10,!!(i%2));
                await pause(32);
            }
            if([5,6,7,8].includes(stage))check(surface().source!=='scene','safe '+n);
            else check(!!surface().view?.sources.has(f.actor),'client viewed '+n);
            osd.cancel();
            await until(()=>!osd.mapped&&!surface().view,'resources released after fade '+n);
            trace.releases++;
            if((n+1)%10===0)await snapshot();
        }
    } finally {
        global.stage.disconnect(timer);
        save('stress',trace);
        await f.close();io.close();
    }
    check(trace.frames>=rounds,'paint samples collected');
    check(trace.bad.length===0,'native allocation followed on all paints, wrong '+trace.bad.length);
    check(trace.samples.at(-1).alive<3,'no retained views');
}
