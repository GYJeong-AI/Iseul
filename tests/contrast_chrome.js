// Verify native foregrounds against the actual shell layers with labels hidden.
// Never alter Text content. Opacity preserves allocation and theme inheritance.
import St from 'gi://St';
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {devices,normal} from './devices.js';
export async function exercise(ctx) {
    const {dir,s,pause,check,save,shot,rect,setWallpaper,until}=ctx;
    const io=devices(ctx);
    const rows=[];
    const capture=async(key,id,node,menu=null)=>{
        if(menu){
            menu.open();
            await until(()=>menu.isOpen&&menu.actor.mapped,'open '+id);
            await pause(485);
        }
        const labels=[],targets=[];
        const walk=(a,path)=>{
            if(!a?.mapped || !a.get_paint_opacity())return;
            const subpath=path.concat(a.style_class||a.constructor?.name||'?').slice(-3);
            if(a instanceof St.Label && a.text?.trim()){
                const text=a.clutter_text;
                const box=rect(a);
                if(box[2]<1||box[3]<1)return;
                const c=a.get_theme_node().get_foreground_color();
                labels.push({id,box,style:subpath.join(' / '),color:[c.red,c.green,c.blue,c.alpha],
                    length:a.text.length,opacity:text.get_paint_opacity()});
                targets.push(text);
                return;
            }
            for(const child of a.get_children())walk(child,subpath);
        };
        walk(node,[]);
        check(labels.length>=1,key+' labels found');
        const opacities=targets.map(t=>t.opacity);
        try {
            await shot(key);
            for(const text of targets)text.opacity=0;
            await pause(89);
            await shot(key+'-base');
        }finally{
            targets.forEach((t,i)=>t.opacity=opacities[i]);
            if(menu)menu.close();
        }
        rows.push({key,labels,geometry:rect(global.stage)});
        save('contrast',rows);
        if(menu)await pause(290);
    };
    try{
        await io.move(557,774,360);
        await normal(ctx);
        s.set_string('ui-language','ko');
        s.set_int('panel-refresh-seconds',15);
        for(const id of ctx.ids)s.set_boolean(id+'-visible',false);
        s.set_int('common-transparency',0);
        s.set_double('common-glass-tint',.15);
        s.set_strv('linked-appearance',['topbar','dock']);
        await pause(480);
        const deep=!!GLib.getenv('DWN_DETAIL');
        const {quickSettings,dateMenu}=Main.panel.statusArea;
        const menus={quick:quickSettings.menu,date:dateMenu.menu,readings:ctx.ext.panel.metrics.menu};
        for(const theme of ['classic','liquid']){
            s.set_string('theme-style',theme);
            for(const mode of ['light','dark']){
                s.set_string('theme-color-mode',mode);
                const extreme=mode==='light'?'shade0':'shade1';
                for(const wall of [extreme,'hues','scene']){
                    setWallpaper(wall+'.png');
                    await pause(wall==='scene'?1010:746);
                    const prefix=[theme,mode,wall].join('-')+'-';
                    await capture(prefix+'panel','panel',Main.panel);
                    if(deep||wall===extreme){
                        for(const [name,menu] of Object.entries(menus))
                            await capture(prefix+name,name,menu.actor,menu);
                    }
                }
            }
        }
    }finally{
        io.close();
    }
}
