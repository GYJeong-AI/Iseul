import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {devices,normal} from './devices.js';
import {record} from './recording.js';

export async function exercise(ctx){
    const {check,until,pause,rect,s,ids,ext,legacy,save}=ctx;
    const io=devices(ctx);
    await io.move(410,480,130);await io.move(208,526,490);
    await normal(ctx);
    for(const id of ids)s.set_boolean(id+'-visible',false);
    for(const id of ['cpu','ram','gpu','vram'])s.set_boolean('topbar-show-'+id,false);
    s.set_string('theme-style','liquid');
    if(!legacy)s.set_strv('linked-appearance',[]);
    s.set_int('dock-glass-radius',24);
    s.set_int('dock-glass-blur',24);
    if(!legacy)s.set_int('dock-glass-refraction',65);
    s.set_double('dock-glass-tint',.15);
    ctx.setWallpaper('stripes.png');
    await pause(1200);
    const settings=new Gio.Settings({schema_id:'org.gnome.shell.extensions.dash-to-dock'});
    const entry=await until(()=>[...(legacy?ext._chrome.dock:ext.dock).entries.values()][0],'dock instance');
    const glass=entry.surface,native=entry.native,slider=native._slider;
    const sample=()=>{
        const hero=glass.actor;
        const info=actor=>actor?.get_stage()?[...rect(actor),actor.has_allocation()]:null;
        return {plate:info(hero),native:info(native),slide:slider.slide_x,slider:info(slider),
            parent:info(slider.child),limits:slider.child.get_clip(),bg:info(entry.background),
            backing:info(entry.backdrop),dash:info(entry.dash),clip:info(glass.clip),viewport:info(glass.view?.actor),
            texture:info(glass.view?.canvas),tile:glass.view?.tile??null,
            shader:glass.mask?.cache?Object.fromEntries(glass.mask.cache):null,
            icons:entry.dash.getAppIcons().map(a=>[info(a),info(a.icon)]),
            mapped:hero.mapped,stage:!!hero.get_stage(),available:hero.visible};
    };
    const start=sample(),notes=[];
    const push=tag=>notes.push([GLib.get_monotonic_time()/1e3,tag]);
    const connected=[];
    for(const [a,label] of [[entry.background,'background'],[glass.actor,'glass'],[entry.dash,'dash']])
        for(const prop of ['mapped','allocation','width'])
            connected.push([a,a.connect('notify::'+prop,()=>push(label+'-'+prop))]);
    if(GLib.getenv('DWN_DETAIL')) {
        const report=tag=>{
            if(notes.length>600)return;
            function box(actor){
                if(!actor)return null;
                const b=actor.get_allocation_box();
                return [b.x1,b.x2-b.x1,actor.has_allocation()];
            }
            notes.push([GLib.get_monotonic_time()/1000,tag,entry.backdrop.remapped,
                entry.dash.mapped,box(entry.background),box(entry.backdrop),box(glass.actor),box(glass.clip),
                box(glass.view?.canvas),glass.mask?.cache?.get('lensW')]);
        };
        for(const signal of ['before-update','prepare-frame','before-paint','after-paint','after-update'])
            connected.push([global.stage,global.stage.connect(signal,()=>report(signal))]);
        for(const [actor,key] of [[entry.background,'bg'],[entry.backdrop,'back'],[glass.actor,'plate'],[glass.clip,'clip']])
            for(const signal of ['notify::mapped','notify::allocation'])
                connected.push([actor,actor.connect(signal,()=>report(key+'-'+signal.slice(8)))]);
    }
    try{
        await record(ctx,async mark=>{
            mark('stable');
            for(let i=0;i<6;i++){
                await pause(184+i*21);
                mark('auto',{i});
                settings.set_boolean('dock-fixed',false);
                settings.set_boolean('autohide',true);
                await pause(490);
                if(slider.slide_x>.10)native._hide();
                await pause(300);
                mark('fixed',{i});
                settings.set_boolean('dock-fixed',true);
                settings.set_boolean('autohide',false);
                await pause(630);
            }
            mark('rest');
        },sample);
        check(slider.slide_x>.96,'dock reopened');
        check(glass.actor.mapped,'glass mapped');
    }finally{
        for(const [actor,id] of connected)actor.disconnect(id);
        save('dock-jump',{start,notes,end:sample(),out:rect(global.stage)});
        io.close();
    }
}
