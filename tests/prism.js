// Optical test chart. Compare actual composited pixels with and without
// the widget face at the same position, keeping its geometry and wallpaper.
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {devices,normal} from './devices.js';

export async function exercise(ctx) {
    const {entries,s,save,setWallpaper,rect,shot,pause,check,until}=ctx;
    const io=devices(ctx);
    await io.move(375,772,250);
    await normal(ctx);
    const m=Main.layoutManager.primaryMonitor;
    const ids=[...ctx.ids,'music'];
    s.set_boolean('music-visible',true);
    s.set_string('ui-language','en');
    s.set_string('theme-color-mode','dark');
    s.set_int('calendar-width',300);
    s.set_strv('linked-appearance',ids);
    s.set_double('common-glass-tint',.1);
    s.set_int('common-transparency',0);
    s.set_int('common-glass-blur',30);
    s.set_int('common-glass-radius',25);
    const at=(x,y)=>({x,y,monitor:0,connector:''});
    s.set_string('positions',JSON.stringify({calendar:at(.85,.015),todo:at(.85,.43),
        weather:at(.99,.01),storage:at(.99,.4),folders:at(.99,.63),
        music:at(.08,.2),network:at(.4,.12)}));
    await until(()=>entries().get('storage')?.tile.rows.size>0,'storage data ready');
    await pause(810);
    const panels=[...entries().values()].map(i=>i.surface);
    check(panels.length===7,'seven widgets measured');
    const subjects=()=>Object.fromEntries(panels.map(p=>[p.id,rect(p.actor)]));
    const data={stage:rect(global.stage),bounds:subjects(),rows:[]};
    const control=entries().get('calendar').surface;
    const region=rect(control.actor);
    const detailed=!!GLib.getenv('DWN_DETAIL');
    async function record(wall,mode,blur,ablation=false) {
        const name=wall+'-'+mode+'-'+blur;
        const scene=wall==='scene'&&blur===30;
        const area=scene?null:region;
        const row={name,region,bounds:subjects(),area:area??[m.x,m.y,m.width,m.height],params:control.params};
        check(control.source==='wallpaper' && control.mask,'optics mapped '+name);
        if(scene)await shot(name+'-actual');
        for (const p of panels) p.content.opacity=0;
        await pause(165);
        await shot(name+'-pane',area);
        if(ablation){
            const reading=control.mask.cache.get('reading');
            control.mask.update({reading:0,optical:0});
            await pause(140);
            await shot(name+'-blur-only',region);
            control.mask.update({reading,optical:1});
        }
        for (const p of panels) p.actor.opacity=0;
        await pause(130);
        await shot(name+'-raw',area);
        for(const p of panels) {p.content.opacity=255;p.actor.opacity=255;}
        data.rows.push(row);
        save('prism',data);
    }
    for(const mode of ['dark','light']){
        s.set_string('theme-color-mode',mode);
        for(const wall of ['scene','stripes',...(detailed?['fine-grid','hues','shade0','shade1']:[])]){
            setWallpaper(wall+'.png');
            s.set_int('common-glass-blur',30);
            await pause(850);
            await record(wall,mode,30,true);
            if(wall==='scene'||wall==='fine-grid'){
                for(const value of [0,16,48]){
                    s.set_int('common-glass-blur',value);
                    await pause(300);
                    await record(wall,mode,value);
                }
            }
        }
    }
    s.set_int('common-glass-blur',30);
    setWallpaper('scene.png');
    await pause(740);
    check(JSON.stringify(rect(control.actor))===JSON.stringify(region),'calendar did not move');
    io.close();
}
