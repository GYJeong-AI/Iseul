// A separate, local notification client on the disposable D-Bus only.
// No calls to the message tray's send, show, update or dismissal routines.
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';
import {devices,normal} from './devices.js';
import {fixture} from './window.js';
import {launch} from './studio.js';

function find(a,fn){
    if(fn(a))return a;
    for(const child of a.get_children()){
        const hit=find(child,fn);
        if(hit)return hit;
    }
    return null;
}
export async function exercise(ctx){
    const {s,ext,check,save,shot,pause,until,dir,rect}=ctx;
    if(GLib.getenv('DBUS_SYSTEM_BUS_ADDRESS')!==GLib.getenv('DBUS_SESSION_BUS_ADDRESS')||
        GLib.get_user_runtime_dir()!==dir+'/runtime'||!GLib.get_user_data_dir().startsWith(dir+'/'))
        throw Error('Private bus required');
    const settings=new Gio.Settings({schema_id:'org.gnome.desktop.notifications'});
    const pref=settings.get_boolean('show-banners');
    const tray=Main.messageTray;
    const io=devices(ctx),clients=[];
    const current=()=>tray._banner??tray._bannerBin.get_children().find(a=>a.has_style_class_name?.('notification-banner'));
    let child,ended=false;
    try{
        await io.move(510,613,260);
        await normal(ctx);
        s.set_strv('linked-appearance',[]);
        s.set_string('theme-style','liquid');
        s.set_string('theme-color-mode','dark');
        s.set_boolean('safe-backdrop',false);
        s.set_int('topbar-glass-blur',24);
        s.set_double('topbar-glass-tint',0);
        s.set_int('topbar-notification-transparency',0);
        settings.set_boolean('show-banners',true);
        const m=Main.layoutManager.primaryMonitor;
        const cover=c=>c.position(m.x+Math.floor((m.width-826)/2),m.y+9);
        const uncover=c=>c.position(m.x+44,m.y+414);
        const open=async name=>{
            const c=await fixture(ctx,826,372,name);
            clients.push(c);
            cover(c);
            return c;
        };
        const a=await open('lemon'),b=await open('ocean');
        await pause(430);
        check(!tray.bannerBlocked&&!current(),'private tray ready');
        // Only the transient notification on this isolated session is actionable.
        child=launch(ctx,['/usr/bin/python3','-B',GLib.getenv('DWN_SOURCE')+'/tests/notification_client.py'],'notification-client.log');
        child.wait_async(null,(c,r)=>{c.wait_finish(r);ended=true;});
        const node=await until(()=>ended||(current()?.mapped&&current()),'D-Bus banner',7500);
        check(!ended,'separate client awaiting action');
        const surface=await until(()=>ext.panel.polish.cards.get(node)?.surface,'notification glass');
        const results=[];
        const probe=async(name,f)=>{
            await pause(480);
            check(current()===node&&node.mapped,'same active notification '+name);
            const box=rect(node),plate=rect(surface.actor);
            const error=Math.max(...box.map((v,i)=>Math.abs(v-plate[i])));
            const sampled=!!surface.view?.sources?.has(f.actor);
            results.push({name,sampled,source:surface.source,box,plate,error});
            save('notify',results);
            check(error<=1,'registered '+name);
            if(!ctx.reference)check(sampled&&surface.source==='scene','visible client '+name);
            await shot('notify-'+name);
        };
        await probe('blue',b);
        uncover(b);
        await probe('yellow',a);
        cover(b);
        await probe('blue-again',b);
        await io.move(...io.point(node),480);
        const button=await until(()=>find(node,c=>c instanceof St.Button&&c.mapped&&
            (c.label==='확인'||!!find(c,n=>n instanceof St.Label&&n.text==='확인'))),'notification button');
        await io.click(button);
        await until(()=>ended,'D-Bus action signal',4000);
        const output=new TextDecoder().decode(GLib.file_get_contents(ctx.dest+'notification-client.log')[1]);
        check(child.get_successful()&&output.split('\n').filter(s=>s==='confirm').length===1,
            'D-Bus client received the selected action once');
        await until(()=>!current()&&!surface.view,'dismissed and scene released');
    }finally{
        if(child&&!ended)child.force_exit();
        settings.set_boolean('show-banners',pref);
        io.close();
        for(const c of clients.reverse())await c.close();
    }
}
