// Capture identical geometry with, then without, real glyphs. Nothing
// under the labels is replaced. The native renderer still composites it.
import Gio from 'gi://Gio';
import St from 'gi://St';
import GLib from 'gi://GLib';
import {devices,normal} from './devices.js';

export async function exercise(ctx){
    const {s,check,shot,pause,entries,save,until,rect,setWallpaper}=ctx;
    const io=devices(ctx);
    const data=[];
    const a11y=new Gio.Settings({schema_id:'org.gnome.desktop.a11y.interface'});
    const detail=!!GLib.getenv('DWN_DETAIL');
    try{
        await io.move(677,555,300);
        await normal(ctx);
        s.set_boolean('music-visible',true);
        s.set_string('ui-language','ko');
        s.set_int('common-transparency',0);
        s.set_double('common-glass-tint',.15);
        s.set_strv('linked-type',[...ctx.ids,'music']);
        s.set_strv('linked-appearance',[...ctx.ids,'music','topbar','dock']);
        for(const key of ['cpu','gpu','ram','vram'])s.set_boolean('topbar-show-'+key,false);
        await pause(530);
        const capture=async (wall,theme,mode,condition)=>{
            const key=[theme,mode,condition,wall].join('-');
            setWallpaper(wall+'.png');
            await pause(wall==='scene'?980:685);
            const labels=[],targets=[];
            function walk(id,a){
                if(!a.mapped || a.opacity<1) return;
                if(a instanceof St.Label && a.text?.trim()){
                    const text=a.clutter_text;
                    const ink=a.get_theme_node().get_foreground_color();
                    const box=rect(a);
                    if(box[2]<1||box[3]<1)return;
                    labels.push({id,box,style:a.style_class,color:[ink.red,ink.green,ink.blue,ink.alpha],
                        opacity:text.get_paint_opacity(),length:a.text.length});
                    targets.push(text);
                    return;
                }
                for(const child of a.get_children())walk(id,child);
            }
            for(const [id,item] of entries())walk(id,item.surface.actor);
            check(labels.length>=50&&new Set(labels.map(x=>x.id)).size===7,key+' foreground identified');
            const opacities=targets.map(t=>t.opacity);
            await shot(key);
            try{
                for(const text of targets)text.opacity=0;
                await pause(110);
                await shot(key+'-base');
            }finally{
                targets.forEach((t,i)=>t.opacity=opacities[i]);
            }
            data.push({key,labels,geometry:rect(global.stage)});
            save('contrast',data);
        };
        for(const theme of ['classic','liquid']){
            s.set_string('theme-style',theme);
            for(const mode of ['light','dark']){
                s.set_string('theme-color-mode',mode);
                if(ctx.scenario==='contrast_more'){
                    s.set_string('glass-quality','power-saving');
                    await capture(mode==='light'?'shade0':'shade1',theme,mode,'save');
                    s.set_string('glass-quality','balanced');
                    const button=entries().get('folders').tile.list.get_first_child();
                    await io.move(...io.point(button),310);
                    check(button.hover,'favorites button hovered');
                    await capture('hues',theme,mode,'hover');
                    await io.move(651,599,320);
                    const inverse=mode==='light'?'#FFFFFF':'#112237';
                    s.set_string('common-text-color',inverse);
                    await capture('scene',theme,mode,'custom');
                    const title=entries().get('calendar').surface.content.get_style();
                    check(title.toLowerCase().includes(inverse.toLowerCase()),'custom ink respected');
                    a11y.set_boolean('high-contrast',true);
                    await until(()=>St.Settings.get().high_contrast,'high contrast override');
                    await capture('scene',theme,mode,'customhc');
                    a11y.set_boolean('high-contrast',false);
                    await until(()=>!St.Settings.get().high_contrast,'restore custom');
                    check(s.get_string('common-text-color')===inverse,'high contrast preserved ink');
                    s.set_string('common-text-color','auto');
                    s.set_int('common-transparency',65);
                    await capture('hues',theme,mode,'clear');
                    s.set_int('common-transparency',0);
                    continue;
                }
                for(const wall of ['shade0','shade1','shade2','hues','scene'])
                    await capture(wall,theme,mode,'normal');
                if(detail){
                    a11y.set_boolean('high-contrast',true);
                    await until(()=>St.Settings.get().high_contrast,'high contrast on');
                    await capture('hues',theme,mode,'high');
                    a11y.set_boolean('high-contrast',false);
                    await until(()=>!St.Settings.get().high_contrast,'high contrast off');
                }
            }
        }
        await pause(270);
        await shot('restored');
    }finally{
        io.close();
        a11y.set_boolean('high-contrast',false);
    }
}
