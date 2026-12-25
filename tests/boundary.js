import * as Main from 'resource:///org/gnome/shell/ui/main.js';

export async function exercise(ctx) {
    const {ext,check,pause,save,s,rect,shot}=ctx;
    const dock=ext.dock.entries.values().next().value;
    const card=ext.board.entries.get('calendar').surface;
    const areas={calendar:card,topbar:ext.panel.segments.at(-1).surface,dock:dock.surface};
    ctx.setWallpaper('black.png');
    for(const k of ['cpu','ram','gpu','vram','codex']) s.set_boolean('topbar-show-'+k,false);
    s.set_strv('linked-appearance',Object.keys(areas));
    s.set_double('common-glass-tint',.8);
    s.set_int('common-glass-blur',0);
    s.set_int('common-glass-refraction',65);
    s.set_int('common-transparency',0);
    card.content.opacity=0;
    await pause(840);
    const rows=[];
    for(const r of [0,12,18,40,60]) {
        s.set_int('common-glass-radius',r);
        await pause(320);
        const data={};
        for(const [name,area] of Object.entries(areas)) {
            const texture=area.mask.get_texture();
            const uniforms=Object.fromEntries(area.mask.cache);
            check(area.mask.enabled,'allocated '+name+' '+r);
            data[name]={rect:rect(area.actor),clip:rect(area.clip),target:area.mask.get_target_size(),
                texture:texture?[texture.get_width(),texture.get_height()]:null,uniforms};
        }
        rows.push({r,data});
        save('boundary',rows);
        await shot('r'+r);
    }
    card.content.opacity=255;
    check(Main.layoutManager.primaryMonitor.width>0,'valid monitor');
}
