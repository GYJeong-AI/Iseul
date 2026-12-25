// Native message header contrast and interaction, on a private bus only.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as MessageTray from 'resource:///org/gnome/shell/ui/messageTray.js';
import {normal,devices} from './devices.js';

export async function exercise(ctx) {
    const {dir,pause,shot,rect,s,check,save,until}=ctx;
    if (!GLib.get_user_data_dir().startsWith(dir+'/') ||
        GLib.getenv('DBUS_SYSTEM_BUS_ADDRESS')!==GLib.getenv('DBUS_SESSION_BUS_ADDRESS'))
        throw Error('Private notification tests only');
    const settings=new Gio.Settings({schema_id:'org.gnome.desktop.notifications'});
    settings.set_boolean('show-banners',false);
    const io=devices(ctx);
    await io.move(142,799,230);
    await normal(ctx);
    const menu=Main.panel.statusArea.dateMenu.menu;
    const source=new MessageTray.Source({title:'Workspace',iconName:'dialog-information-symbolic'});
    Main.messageTray.add(source);
    const send=i=>source.addNotification(new MessageTray.Notification({source,title:'Design review '+i,
        body:'Review the colours of the right panel. Verify that the notification time and controls remain readable. Use the calendar to choose a day.',urgency:MessageTray.Urgency.LOW,resident:true}));
    send(1);
    const find=(a,style)=>{
        if(a.has_style_class_name?.(style)&&a.mapped)return a;
        for(const c of a.get_children()){
            const match=find(c,style);
            if(match)return match;
        }
        return null;
    };
    const rows=[],failures=[];
    const probe=!!GLib.getenv('DWN_DETAIL');
    const snapshots=[];
    const geometry=key=>{
        // The 46 list item and its clip can be smaller than the icon inside.
        const trail=[];
        const trace=(a,depth=0)=>{
            if(depth>30)return;
            trail.push({depth,name:a.constructor.name,style:a.style_class??'',visible:a.visible,mapped:a.mapped,
                box:rect(a),raw:[a.x,a.y,a.width,a.height],scale:[a.scale_x,a.scale_y],opacity:a.opacity,
                clip:typeof a.has_clip==='function'&&a.has_clip()?a.get_clip():null});
            for(const c of a.get_children())trace(c,depth+1);
        };
        const list=find(menu.box,'message-list');
        if(list)trace(list);
        snapshots.push({key,trail});
        save('message-actors',snapshots);
    };
    const capture=async(key,group)=>{
        await pause(260);
        const labels=[],targets=[];
        let frontCard=null;
        const walk=(a,owner='')=>{
            if(!a.mapped||!a.get_paint_opacity())return;
            // In the collapsed stack, GNOME keeps the covered cards mapped.
            // Their boxes overlap the front glyphs and must not count twice.
            if(group===false && a.has_style_class_name?.('message')) {
                if(frontCard)return;
                frontCard=a;
            }
            const type=a.style_class?.split(' ').find(i=>
                /^(event-time|message-(?:collapse-button|close-button|expand-button|list-clear-button|source-icon|source-title|group-title|media-control))$/.test(i));
            owner=type??owner;
            const clear=type==='message-list-clear-button'&&a.get_child?.();
            if(owner&&(a instanceof St.Label||a instanceof St.Icon||clear)) {
                const box=rect(clear||a);
                const [x,y,w,h]=box;
                const target=clear||(a instanceof St.Label?a.clutter_text:a);
                if(w<2||h<2||y<32||y+h>global.stage.height-40||x<0||x+w>global.stage.width)return;
                const c=a.get_theme_node().get_foreground_color();
                labels.push({id:owner,style:(a instanceof St.Label||clear)?'text':'icon',box,
                    opacity:target.get_paint_opacity(),color:[c.red,c.green,c.blue,c.alpha]});
                targets.push(target);
                return;
            }
            for(const c of a.get_children())walk(c,owner);
        };
        walk(menu.box);
        if(probe)geometry(key);
        await shot(key);
        const alpha=targets.map(a=>a.opacity);
        targets.forEach(a=>a.opacity=0);
        try {
            await pause(142);
            await shot(key+'-base');
        } finally {
            targets.forEach((a,i)=>a.opacity=alpha[i]);
        }
        rows.push({key,geometry:rect(global.stage),group,labels});
        save('message-ink',rows);
        for(const [role,desc] of [['event-time','date'],['message-close-button','close icon']]){
            if(!labels.some(a=>a.id===role)){
                failures.push(key+' '+desc);
                if(probe){
                    await pause(800);
                    geometry(key+'-later');
                    await shot(key+'-later');
                }
            }else check(true,key+' '+desc+' visible');
        }
    };
    try {
        for(const n of [1,3]){
            if(n===3){send(2);send(3);}
            for(const material of ctx.stock?['stock']:['classic','liquid']){
                for(const mode of ctx.stock?['default','reopen']:['light','dark']){
                    if(!ctx.stock){
                        s.set_string('theme-style',material);
                        s.set_string('theme-color-mode',mode);
                        s.set_string('topbar-mode','inherit');
                    }
                    await pause(315);
                    menu.open();
                    await until(()=>menu.isOpen&&menu.actor.mapped,'date menu opened');
                    await pause(440);
                    const group=find(menu.box,'message-notification-group');
                    const k=material+'-'+mode;
                    await capture(k+(n===1?'-single':'-list'),group?.expanded??null);
                    if(n===3&&group&&!group.expanded){
                        group.emit('expand-toggle-requested');
                        await pause(465);
                        check(group.expanded,k+' expandable group');
                        await capture(k+'-expanded',true);
                        if(material==='liquid'){
                            const collapse=find(menu.box,'message-collapse-button');
                            check(!!collapse?.mapped,k+' collapse available');
                            await io.move(...io.point(collapse),214);
                            await capture(k+'-hover',true);
                            collapse.grab_key_focus();
                            await capture(k+'-focus',true);
                            await io.click(collapse);
                            await until(()=>!group.expanded,'collapse via pointer');
                            await io.move(142,799,250);
                        } else group.emit('expand-toggle-requested');
                        await pause(340);
                    }
                    menu.close();
                    await pause(295);
                }
            }
        }
        if(failures.length)check(false,'missing '+failures.join(', '));
        check(!global.stage.get_grab_actor(),'no leaked input grab');
    } finally {
        menu.close(false);
        source.destroy();
        io.close();
    }
}
