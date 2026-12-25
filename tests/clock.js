// Retain the real GNOME clock allocation, button, icon, capsule and font.
// Override only the text, in the disposable profile, to compare fixed readings.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {devices,normal} from './devices.js';

export async function exercise(ctx) {
    const {s,ext,check,rect,save,shot,pause}=ctx;
    const io=devices(ctx);
    const desktop=new Gio.Settings({schema_id:'org.gnome.desktop.interface'});
    desktop.set_boolean('clock-show-seconds',false);
    const clock=Main.panel.statusArea.dateMenu._clockDisplay;
    const initial=clock.text;
    const group=Main.panel._centerBox;
    const rows=[];
    const deep=!!GLib.getenv('DWN_DETAIL');
    const ko='12월 17일 (목)  19:29:05';
    const read=(value)=>[value.x,value.y,value.width,value.height];
    const getCapsule=()=>ext.panel.segments.find(p=>p.button===group).surface.actor;
    await io.move(511,540,220);
    await normal(ctx);
    s.set_strv('linked-appearance',[]);
    s.set_string('topbar-mode','dark');
    s.set_int('topbar-glass-radius',26);
    s.set_int('topbar-glass-blur',24);
    s.set_double('topbar-glass-tint',0);
    s.set_int('panel-refresh-seconds',15);
    const snap=async(id,text,font='Sans',size=13,height=28)=>{
        s.set_string('topbar-body-font',font);
        s.set_int('topbar-height',height);
        s.set_int('topbar-body-size',size);
        clock.text=text;
        await pause(275);
        if(clock.text!==text){clock.text=text;await pause(140);}
        check(clock.text===text && clock.mapped && getCapsule().mapped,'mapped '+id);
        const label=clock.clutter_text;
        const [ink,logical]=label.get_layout().get_pixel_extents();
        const [x,y,w,h]=rect(getCapsule());
        const box=[x-12,0,w+24,y+h+9];
        const row={id,text,font,size,height,ink:read(ink),logical:read(logical),box,capsule:[x,y,w,h],
            group:rect(group),clock:rect(clock),label:rect(label),panel:rect(Main.panel),
            positions:[clock.translation_y,label.translation_y],native:label.get_layout_offsets?.(),
            scale:clock.get_resource_scale?.()};
        rows.push(row);
        save('clock',rows);
        await shot(id,box);
        const opacity=label.opacity;
        try {
            label.opacity=0;
            await pause(74);
            await shot(id+'-raw',box);
        } finally {label.opacity=opacity;}
    };
    try {
        await snap('ko',ko);
        await snap('ko-ones','12월 17일 (목)  11:11:11');
        await snap('digits','19:29:05');
        await snap('en','Thu Dec 17  7:29:05 PM');
        await snap('ko-small',ko,'Sans',10,24);
        await snap('ko-large',ko,'Sans',22,28);
        await snap('ko-max',ko,'Sans',28,36);
        await snap('latin','Wed 16 Dec  19:29:05','Ubuntu Sans',14,28);
        if(deep){
            await snap('ko-font',ko,'Noto Sans CJK KR',13);
            await snap('ru','Чт, 17 дек.  19:29','Sans',13);
            await snap('ar','الخميس ١٧ ديسمبر  ١٩:٢٩','Sans',13);
            await snap('ja','12月17日（木）19:29:05','Sans',13);
            s.set_string('topbar-mode','light');
            await snap('light',ko);
        }
        s.set_string('theme-style','classic');
        s.set_string('topbar-mode','dark');
        await snap('classic',ko);
        await io.click(io.point(clock));
        await pause(345);
        check(Main.panel.statusArea.dateMenu.menu.isOpen,'opens on clock');
        Main.panel.statusArea.dateMenu.menu.close(false);
    } finally {clock.text=initial;io.close();}
}
