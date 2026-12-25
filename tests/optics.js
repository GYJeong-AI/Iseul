import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {fixture} from './window.js';

export async function exercise(ctx) {
    const {check,save,pause,until,rect,ext,shot,s}=ctx;
    const dock=ext.dock.entries.values().next().value;
    const bar=ext.panel.segments.at(-1).surface;
    const surfaces={topbar:bar,dock:dock.surface,calendar:ext.board.entries.get('calendar').surface};
    const m=Main.layoutManager.primaryMonitor;
    const logs=[];
    const capture=async name=>{
        await pause(530);
        const entries=Object.fromEntries(Object.entries(surfaces).map(([k,surface])=>[k,
            {params:surface.params,rect:rect(surface.actor),source:surface.source}]));
        logs.push({name,entries});
        save('optics',logs);
        await shot(name);
    };
    for(const k of ['cpu','ram','gpu','vram','codex']) s.set_boolean('topbar-show-'+k,false);
    ctx.setWallpaper('stripes.png');
    await pause(730);
    await capture('desktop-stripes');
    s.set_strv('linked-appearance',['calendar','topbar','dock']);
    s.set_int('common-glass-blur',0);
    s.set_int('common-glass-refraction',0);
    s.set_int('common-transparency',0);
    await capture('wall-zero');
    s.set_int('common-glass-refraction',65);
    await capture('wall-lens');
    s.set_int('common-glass-blur',24);
    await capture('wall-balanced');
    const f=await fixture(ctx,Math.round(m.width*.75),m.height);
    f.position(m.width-f.actor.width,0);
    await pause(330);
    for(const n of [0,24,60]) {
        s.set_int('common-glass-blur',n);
        await capture('focus-'+n);
        for(const id of ['topbar','dock']) {
            const entry=surfaces[id];
            check(entry.view.sources.has(f.actor),'real window sampled '+id+' '+n);
            check(Math.abs(entry.mask.cache.get('softness')-n*.125*.47)<.01,'live blur '+id+' '+n);
        }
    }
    s.set_int('common-glass-blur',0);
    for(const n of [0,65,100]) {
        s.set_int('common-glass-refraction',n);
        await capture('bend-'+n);
        for(const id of ['topbar','dock'])
            check(Math.abs(surfaces[id].mask.cache.get('strength')-n/65)<.001,'refraction '+id+' '+n);
    }
    s.set_strv('linked-appearance',['calendar','topbar']);
    s.set_int('dock-glass-blur',11);
    s.set_int('common-glass-blur',47);
    await capture('independent');
    check(Math.abs(bar.params.softness-47*.125*.47)<.001,'common setting retained');
    check(Math.abs(dock.surface.params.softness-11*.125*.47)<.001,'custom setting retained');
    s.set_string('theme-style','classic');
    await capture('classic');
    check(dock.surface.source==='wallpaper'&&bar.source==='wallpaper','classic has no live window samples');
    s.set_string('theme-style','liquid');
    s.set_string('glass-quality','power-saving');
    await capture('low-power');
    check(!bar.view && !dock.surface.view,'opt-in low power releases scene');
    s.set_string('glass-quality','balanced');
    await until(()=>bar.view && dock.surface.view,'balanced');
    await f.close();
    await pause(360);
    check(!bar.view.sources.has(f.actor),'destroyed client released');
    ctx.setWallpaper('capsules.png');
    s.set_strv('linked-appearance',['calendar','topbar','dock']);
    s.set_int('common-glass-refraction',65);
    s.set_int('common-glass-blur',24);
    await pause(600);
    await capture('capsules');
}
