// Check actual destruction independently of the JS weak reference diagnostic.
// Do not poll a weak reference during the normal lifecycle or keep actor handles in the ledger.
import GLib from 'gi://GLib';
import System from 'system';
import Gio from 'gi://Gio';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as Popup from 'resource:///org/gnome/shell/ui/popupMenu.js';
import {collect} from './panel_owners.js';

const now=()=>GLib.get_monotonic_time()/1000;

function nativeButtons(){
    const metrics=new PanelMenu.Button(.5,'Isolated sample');
    metrics.menu.addMenuItem(new Popup.PopupMenuItem('Sample row'));
    const shortcut=new PanelMenu.Button(.5,'Action',true);
    Main.panel.addToStatusArea('dwn-fixture-one',metrics,0,'right');
    Main.panel.addToStatusArea('dwn-fixture-two',shortcut,-1,'right');
    return {metrics,shortcut};
}

function removeNative(root){
    for(const b of [root.metrics,root.shortcut]){
        if(b.menu?.isOpen)b.menu.close(false);
        b.menu?.disconnectObject?.(Main.panel);
        b.destroy();
    }
}

function markDestroyed(ledger,key){
    return ()=>{ledger[key]=(ledger[key]??0)+1;};
}

function observe(root,activity){
    const refs=collect(root,{control:{marker:true}});
    const objects=[['metrics',root.metrics],['shortcut',root.shortcut],
        ...(root.segments??[]).map((s,n)=>['surface'+n,s.surface.actor])];
    for(const [key,actor] of objects){
        activity[key]=0;
        actor.connect('destroy',markDestroyed(activity,key));
    }
    return refs;
}

function released(root){
    const owners=[root.life,root.polish?.life,...(root.segments??[]).map(a=>a.life)].filter(Boolean);
    const glass=(root.segments??[]).map(a=>a.surface);
    return {owners:owners.length,ended:owners.every(o=>o.destroyed),
        viewsReleased:glass.every(a=>a._disposed&&a.life.destroyed&&!a.view&&!a.mask&&!a.blur),
        deferred:glass.filter(a=>a.disposeSignal).length,
        visibleWhileDeferred:glass.filter(a=>a.disposeSignal&&a.actor.visible).length,
        timers:owners.reduce((n,o)=>n+o._sources.size,0),
        cleanup:owners.reduce((n,o)=>n+o._cleanups.length,0),
        feeds:root.feeds?.size??0,menus:root.polish?.menus?.size??0,
        watchers:root.polish?.watchers?.size??0,
        cards:root.polish?.cards?.size??0,sliders:root.polish?.sliders?.size??0,
        arrows:root.polish?.arrows?.size??0,pending:(root.segments??[]).filter(x=>x.pending).length};
}

export async function exercise(ctx){
    const {s,ext,pause,until,save,check}=ctx;
    const native=!!GLib.getenv('DWN_DETAIL');
    const rounds=Number(GLib.getenv('DWN_ROUNDS')||15);
    const capture=!!GLib.getenv('DWN_NAMES');
    const extended=capture||!!GLib.getenv('DWN_DENSE');
    if(capture&&(GLib.get_home_dir()!==ctx.dir+'/user'||GLib.get_user_runtime_dir()!==ctx.dir+'/runtime'))
        throw Error('disposable process only');
    const roles=native?['dwn-fixture-one','dwn-fixture-two']:['dwn-metrics','dwn-system'];
    const rows=[],refs=[],settled=[];
    const describe=()=>save('detach',{native,rounds,rows,settled});
    const manager=Main.panel.menuManager;
    s.set_boolean('topbar-visible',false);
    for(const k of ['codex','gpu','vram'])s.set_boolean('topbar-show-'+k,false);
    for(const k of ['cpu','ram'])s.set_boolean('topbar-show-'+k,true);
    await until(()=>!ext.panel,'disabled for control');
    await pause(550);
    const menuCount=manager._menus?.length;
    const engine=ext.board.context.engine;
    const baseline=engine.count;
    for(let i=1;i<=rounds;i++){
        if(!native){
            s.set_boolean('topbar-visible',true);
            await until(()=>ext.panel,'panel enabled');
        }
        let subject=native?nativeButtons():ext.panel;
        await pause(245);
        const activeFeeds=engine.count-baseline;
        const dead={};
        if(capture){
            // Plain tags hold no references to the widget or our ledger.
            subject.metrics.__iseulPanelDetachProbe={};
            subject.metrics.menu.__iseulMenuDetachProbe={};
        }
        refs.push(observe(subject,dead));
        const opened=i%3===1;
        if(opened){
            subject.metrics.menu.open(false);
            await until(()=>subject.metrics.menu.isOpen,'metrics menu open');
            await pause(125);
        }
        const start=now();
        if(native)removeNative(subject);
        else{
            s.set_boolean('topbar-visible',false);
            await until(()=>!ext.panel,'panel disabled');
        }
        const info=released(subject);
        subject=null;
        const row={cycle:i,opened,ms:now()-start,dead:{...dead},...info,activeFeeds,extraFeeds:engine.count-baseline,
            detached:roles.every(k=>!Main.panel.statusArea[k]),
            manager:manager._menus?.length===menuCount,active:!!manager.activeMenu,
            bannerBlocked:!!Main.messageTray.bannerBlocked,weakObjects:Object.keys(refs.at(-1)).length};
        rows.push(row);
        // With NO_LAYOUT the lens is hidden and torn down immediately.
        // A queued allocation still owns its actor until before-paint.
        row.initial={...dead};
        if(info.deferred){
            const paint=global.stage.connect('after-paint',()=>{
                if(row.paintMs==null){
                    row.paintMs=now()-start;
                    row.dead={...dead};
                }
            });
            try{await until(()=>row.paintMs!=null,'first paint after teardown');}
            finally{global.stage.disconnect(paint);}
        }
        describe();
        check(row.initial.metrics===1&&row.initial.shortcut===1&&row.viewsReleased&&!row.visibleWhileDeferred,
            'immediate button teardown and release of source views');
        check(Object.keys(row.dead).length===(native?2:5)&&Object.values(row.dead).every(n=>n===1),
            'buttons and glass actors destroyed once');
        check(row.detached&&row.manager&&!row.active&&!row.bannerBlocked,'menu, notification and roles released');
        check(row.ended&&!row.timers&&!row.cleanup&&!row.feeds&&!row.menus&&!row.watchers&&
            !row.cards&&!row.sliders&&!row.arrows&&!row.pending,'owned signals, handlers and styles cleared');
        check(!row.extraFeeds&&row.activeFeeds===(native?0:1),'CPU and memory subscription released');
        await pause(235);
        // No forced collection or weak dereference during the cycles.
    }
    if(capture){
        const scratch=ctx.dir+'/panel-graph.txt';
        await pause(220);
        System.gc();
        await pause(68);
        System.dumpHeap(scratch);
        const child=Gio.Subprocess.new(['/usr/bin/python3','-B',GLib.getenv('DWN_SOURCE')+'/tests/panel_roots.py'],0);
        await new Promise(resolve=>child.wait_async(null,resolve));
        check(child.get_successful()&&!GLib.file_test(scratch,GLib.FileTest.EXISTS),'aggregate panel graph');
    }
    const start=now();
    for(let i=0;i<(extended?90:25);i++){
        await pause(220);
        System.gc();
        await pause(68);
        const live=refs.map((entries,j)=>{
            const keys=Object.keys(entries).filter(k=>entries[k].deref()!==undefined);
            return {cycle:j+1,n:keys.length,button:keys.includes('metrics'),owner:keys.includes('panel'),
                control:keys.includes('control')};
        }).filter(x=>x.n>0);
        settled.push({ms:now()-start,live});
        describe();
        if(!live.length)break;
    }
    check(!settled.at(-1).live.length,'all JS wrappers retired after bounded observation');
    s.set_boolean('topbar-visible',true);
    await pause(415);
}
