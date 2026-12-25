// Monitor JS and GObject wrappers across panel rebuilds. No strong client
// references cross idle turns, including detached PopupMenu instances.
import GLib from 'gi://GLib';
import System from 'system';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';

export function collect(root,extra){
    const capture={};
    function add(path,value){
        if(!value||!['object','function'].includes(typeof value))return;
        capture[path]=new WeakRef(value);
    }
    function walk(path,a){
        if(!a)return;
        add(path,a);
        if(a._delegate)add(path+'.delegate',a._delegate);
        for(const [i,c] of (a.get_children?.()??[]).entries())walk(path+'/'+i+'-'+c.constructor.name,c);
    }
    for(const name of ['polish','statements','life','segments','strip','compact'])add(name,root[name]);
    for(const [index,seg] of (root.segments??[]).entries()) {
        add('segment'+index,seg);
        add('mask'+index,seg.surface.mask);
        add('view'+index,seg.surface.view);
        walk('plate'+index,seg.surface.actor);
    }
    for(const key of ['metrics','shortcut']){
        const b=root[key];
        if(!b)continue;
        walk(key,b.container);
        add(key+'.menu',b.menu);
        walk(key+'.box',b.menu?.box);
        walk(key+'.pointer',b.menu?.actor);
    }
    add('panel',root);
    for(const [name,obj] of Object.entries(extra))add(name,obj);
    return capture;
}
export async function exercise(ctx){
    const {s,ext,check,pause,save,until}=ctx;
    const results=[],pending=[];
    const manager=Main.panel.menuManager;
    const bare=!!GLib.getenv('DWN_DETAIL');
    s.set_boolean('topbar-visible',false);
    for(const k of ['cpu','gpu','vram','ram'])s.set_boolean('topbar-show-'+k,false);
    await pause(550);
    const initial=manager?._menus?.length;
    for(let i=1;i<=15;i++){
        let simple=null;
        if(bare){
            const metrics=new PanelMenu.Button(.5,'Test area');
            const shortcut=new PanelMenu.Button(.5,'Quick action',true);
            Main.panel.addToStatusArea('dwn-fixture-one',metrics,0,'right');
            Main.panel.addToStatusArea('dwn-fixture-two',shortcut,-1,'right');
            simple={metrics,shortcut};
        }else {
            s.set_boolean('topbar-visible',true);
            await until(()=>ext.panel,'on');
        }
        await pause(245);
        let current=bare?simple:ext.panel;
        pending.push(collect(current,{}));
        if((ctx.scenario==='panel_release'||ctx.scenario==='panel_older')&&i%3===1){
            current.metrics.menu.open(false);
            await until(()=>current.metrics.menu.isOpen,'visible menu');
            await pause(125);
        }
        if(ctx.scenario==='panel_cleanup'){
            for(const b of [current.metrics,current.shortcut])b.menu?.disconnectObject?.(Main.panel);
        }
        current=null;
        if(bare){
            simple.metrics.destroy();
            simple.shortcut.destroy();
            simple=null;
        }else {
            s.set_boolean('topbar-visible',false);
            await until(()=>!ext.panel,'off');
        }
        await pause(235);
        System.gc();
        await pause(89);
        System.gc();
        await pause(65);
        const holds={};
        for(const row of pending.slice(0,-1)){
            for(const [key,weak] of Object.entries(row)){
                if(weak.deref()===undefined)delete row[key];
                else holds[key]=(holds[key]??0)+1;
            }
        }
        results.push({i,holds,menus:manager?._menus?.length});
        save('buttons',results);
        check(initial===manager?._menus?.length,'menu released');
        if(ctx.scenario==='panel_release'||ctx.scenario==='panel_older'){
            check(!manager?.activeMenu,'no active popup');
            if(ctx.scenario==='panel_release')
                check(!Object.keys(holds).length,'all prior wrappers released');
            check(!Main.messageTray.bannerBlocked,'banners available');
        }
    }
    // GNOME 46 may release a destroyed wrapper after additional main-loop
    // turns. Diagnose that latency separately from steadily retained owners.
    const settle=[];
    const start=GLib.get_monotonic_time();
    for(let i=0;i<20;i++){
        await pause(220);
        System.gc();
        await pause(68);
        const remaining=pending.map((row,j)=>{
            const alive=Object.entries(row).filter(([,ref])=>ref.deref()!==undefined);
            return {index:j+1,count:alive.length,first:alive[0]?.[0]};
        }).filter(r=>r.count);
        settle.push({ms:(GLib.get_monotonic_time()-start)/1000,remaining});
        save('settled',settle);
        if(!remaining.length)break;
    }
    if(ctx.scenario==='panel_release'||ctx.scenario==='panel_older')
        check(!settle.at(-1).remaining.length,'all wrappers released after settling');
    s.set_boolean('topbar-visible',true);
    await pause(415);
}
