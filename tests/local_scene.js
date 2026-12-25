// Private lab only. Change only the window behind the surface, never the wallpaper.
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as End from 'resource:///org/gnome/shell/ui/endSessionDialog.js';
import St from 'gi://St';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {fixture} from './window.js';
import Clutter from 'gi://Clutter';
import {normal,devices} from './devices.js';
import {privateBanners} from './banner_scene.js';

export function confirmation(ctx) {
    if(GLib.getenv('DBUS_SYSTEM_BUS_ADDRESS')!==GLib.getenv('DBUS_SESSION_BUS_ADDRESS') ||
        !GLib.get_user_data_dir().startsWith(ctx.dir+'/'))throw Error('private lab required');
    const dialog=Main.layoutManager.modalDialogGroup.get_children().find(d=>d instanceof End.EndSessionDialog);
    let confirms=0;
    dialog._confirm=async()=>{confirms++;};
    dialog._startTimer=()=>{};
    dialog._totalSecondsToStayOpen=dialog._secondsLeft=60;
    dialog._updateInfo={UpdatePrepared:false,UpdateTriggered:false,PreparedUpgrade:{}};
    dialog._checkBox?.hide();
    return {dialog,noAction:()=>ctx.check(!confirms,'no confirmation')};
}

export async function exercise(ctx){
    const {ext,s,check,until,rect,save,shot,pause,dir}=ctx;
    if(GLib.getenv('DBUS_SYSTEM_BUS_ADDRESS')!==GLib.getenv('DBUS_SESSION_BUS_ADDRESS') ||
        !GLib.get_user_data_dir().startsWith(dir+'/'))throw Error('private lab required');
    const io=devices(ctx);
    await io.move(400,455,240);
    await io.move(520,500,320);
    await normal(ctx);
    s.set_string('theme-color-mode','dark');
    const {width:w,height:h}=Main.layoutManager.primaryMonitor;
    const blue=await fixture(ctx,w,h,'ocean');
    const gold=await fixture(ctx,w,h,'lemon');
    const panel=ext.panel,polish=panel.polish,rows=[];
    const pair=async(name,surface)=>{
        check(surface?.actor.mapped,name+' mapped');
        const [x,y,W,H]=rect(surface.actor);
        const top=y+h/2>h?Math.max(0,h-blue.actor.height):0;
        blue.position(0,top);
        const area=[x+Math.floor(W*.13),y+Math.floor(H*.18),Math.floor(W*.74),Math.floor(H*.64)];
        const row={name,area,source:surface.source,overview:Main.overview.visible,
            safe:s.get_boolean('safe-backdrop'),windows:global.window_group.mapped};
        for(const tag of ['gold','blue']){
            gold.position(tag==='blue'?w+100:0,top);
            await pause(200);
            row[tag]=[blue,gold].map(f=>!!surface.view?.sources?.has(f.actor));
            await shot(name+'-'+tag,area);
            if(name==='shutdown')await shot(name+'-full-'+tag);
        }
        if(W>110 && name!=='volume' && name!=='banner'){
            gold.position(x+Math.round(W/2),top);
            await pause(240);
            await shot(name+'-split',area);
            if(name==='shutdown')await shot('shutdown-full-split');
        }
        rows.push(row);
        save('scene',rows);
    };
    const {dialog,noAction}=confirmation(ctx);
    for(const [type,name] of ['logout','shutdown','restart'].entries()){
        dialog._type=type;
        dialog._updateButtons();dialog._sync();dialog.open();polish.scan();
        await pause(520);
        const card=dialog.dialogLayout._dialog??dialog.dialogLayout;
        const glass=polish.cards.get(card)?.plate?.glass;
        await pair(name,glass);
        if(type===1){
            s.set_boolean('safe-backdrop',true);await pause(280);
            check(glass.source==='wallpaper','explicit wallpaper fallback');
            s.set_boolean('safe-backdrop',false);await pause(300);
            check(glass.source===rows.at(-1).source,'return to prior source');
        }
        dialog.close();await pause(430);
        check(!glass.view,name+' released');
    }
    noAction();
    for(const [i,item] of panel.segments.entries())await pair('panel-'+i,item.surface);
    const dock=ext.dock.entries.values().next().value;
    await pair('dock',dock.surface);
    try{
        const icon=dock.native.dash.getAppIcons().find(a=>a.mapped&&a.app?.get_id());
        const [x,y,W,H]=rect(icon);
        await io.move(332,334,175);
        await normal(ctx);
        await io.move(x+W/2-2,y+H/2,240);
        await io.move(x+W/2,y+H/2,860);
        const label=icon.get_parent().label;
        save('pointer',{box:rect(icon),hover:icon.hover,at:global.get_pointer().slice(0,2),label:rect(label)});
        await until(()=>label.mapped,'native dock tooltip');
        await pair('dock-label',dock.cards.get(label).surface);
        await io.click(icon,3);
        await pause(550);
        check(icon._menu?.isOpen,'dock context opened');
        await pair('dock-menu',dock.popups.get(icon._menu).surface);
        await io.key(Clutter.KEY_Escape);
        await io.move(500,390,460);
        check(!icon._menu.isOpen,'dock context closed');
    }finally{io.close();}
    const task=ctx.entries().get('todo').tile;
    for(const [key,menu] of [['dateMenu',Main.panel.statusArea.dateMenu.menu],
        ['quickSettings',Main.panel.statusArea.quickSettings.menu],
        ['metrics',panel.metrics.menu]]){
        menu.open();await pause(690);
        const p=polish.menus.get(menu)??panel.popups.find(p=>p.menu===menu);
        await pair(key,p.surface);
        menu.close();await pause(380);
    }
    task.openOptions();
    await pause(570);
    check(task.menu?.isOpen,'native task menu');
    await pair('tasks',task.popup.surface);
    task.menu.close();await pause(385);
    const tip=new St.Label({style_class:'panel-tooltip',text:'Window backdrop',reactive:false,style:'padding:18px;'});
    tip.set_position(290,174);
    Main.uiGroup.add_child(tip);polish.scan();await pause(420);
    await pair('tooltip',polish.cards.get(tip).surface);
    tip.destroy();
    const osd=Main.osdWindowManager._osdWindows[0];
    osd.setIcon(Gio.ThemedIcon.new('audio-volume-medium-symbolic'));osd.setLevel(.45);osd.show();
    await pause(320);
    await pair('volume',polish.cards.get(osd._hbox).surface);
    osd.cancel();await pause(470);
    const {send,tray,cleanup}=privateBanners(ctx);
    send();await until(()=>tray._banner?.mapped,'banner visible');await pause(430);
    await pair('banner',polish.cards.get(tray._banner).surface);
    cleanup();await pause(420);
    await gold.close();await blue.close();
    for(const row of rows)check(!row.overview && !row.safe && row.windows && row.source==='scene'&&row.gold.every(Boolean)&&row.blue[0]&&!row.blue[1],row.name+' tracks window change');
}
