// Private test bus only. All changes are temporary and affect virtual outputs.
import Gio from 'gi://Gio';
import GObject from 'gi://GObject';
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

// Optional diagnostic names for the compositor's allocation log. Use the
// same instrumentation with Studio open, with Next alone and with stock Shell.
export function labelStage() {
    let markId=0;
    const debug=!!GLib.getenv('DWN_NAMES');
    const tagSignals=[];
    const seen=new WeakSet();
    const visit=(a,path)=>{
        if(seen.has(a)) return;
        seen.add(a);
        const type=GObject.type_name_from_instance(a);
        const label=type+(a.style_class?'-'+a.style_class.replaceAll(' ','_'):'');
        const code=path+'/'+label;
        if(type==='ClutterActor'&&!a.name) a.name=code.slice(-158)+'-'+(++markId);
        tagSignals.push([a,a.connect('child-added',(_parent,node)=>visit(node,code))]);
        for(const child of a.get_children())visit(child,code);
    };
    if(debug) visit(global.stage,'');
    return ()=>{
        if (!debug) return;
        const live=new Set();
        const current=a=>{live.add(a);for(const c of a.get_children())current(c);};
        current(global.stage);
        for(const [obj,key] of tagSignals)if(live.has(obj))obj.disconnect(key);
    };
}
export async function exercise(ctx) {
    const {ext,check,save,actor,entries,rect,shot,pause,s,until}=ctx;
    const finishLabels=labelStage();
    const detail=!ctx.stock && GLib.file_test(GLib.getenv('DWN_LAB')+'/fine-grid.png',GLib.FileTest.EXISTS);
    const board=ext?.board;
    const adapter=board?.adapter;
    const proxy=ctx.stock?await new Promise((resolve,reject)=>Gio.DBusProxy.new_for_bus(
        Gio.BusType.SESSION,Gio.DBusProxyFlags.DO_NOT_AUTO_START,null,'org.gnome.Mutter.DisplayConfig',
        '/org/gnome/Mutter/DisplayConfig','org.gnome.Mutter.DisplayConfig',null,(_p,r)=>{
            try {resolve(Gio.DBusProxy.new_for_bus_finish(r));} catch(e){reject(e);}
        })):await until(()=>adapter._displayConfig,'private display proxy');
    const call=(method,params=null)=>new Promise((resolve,reject)=>{
        proxy.call(method,params,Gio.DBusCallFlags.NONE,6000,null,(p,r)=>{
            try {resolve(p.call_finish(r).deepUnpack());}catch(e){reject(e);}
        });
    });
    const current=()=>call('GetCurrentState');
    const [,physical,logical,features]=await current();
    const config={physical,logical,features,steps:[],skipped:[]};
    const saveState=()=>save('outputs',config);
    saveState();
    check(GLib.getenv('DWN_LAB')+'/runtime'===GLib.get_user_runtime_dir() &&
        GLib.getenv('DBUS_SYSTEM_BUS_ADDRESS')===GLib.getenv('DBUS_SESSION_BUS_ADDRESS') &&
        physical.length>0 && physical.every(x=>/^Meta-\d+$/.test(x[0][0])),'isolated virtual outputs');
    const probe=GLib.getenv('DWN_LAYOUT_PROBE');
    const observer=probe?(await import('./window_group_probe.js')).observe(ctx,probe):null;
    const modes=physical.map(([spec,available])=>{
        const [mode,w,h,hz,preferred,scales]=available.find(v=>v[6]['is-current']?.deepUnpack())??available[0];
        return {connector:spec[0],mode,w,h,hz,preferred,scales};
    }).sort((a,b)=>b.w-a.w);
    config.modes=modes;
    const active=adapter?.getMonitors()??[];
    const secondary=active.find(m=>!m.primary);
    const repeats=Number(GLib.getenv('DWN_ROUNDS')||0);
    if(repeats)check(!!secondary && !ctx.stock,'test card has a separate virtual output');
    if(secondary){
        board.move(actor('todo'),secondary.workArea.x+80,secondary.workArea.y+70);
        board.save('todo',actor('todo'));
        await pause(380);
    }
    const positions=s?.get_string('positions')??'{}';
    const anchor=JSON.parse(positions).todo;
    const take=async name=>{
        await pause(750);
        const [,_,displays]=await current();
        if(ctx.stock) {
            const row={name,displays};
            config.steps.push(row);
            saveState();
            await shot('display-'+name);
            return row;
        }
        const monitors=adapter.getMonitors();
        const widgets=Object.fromEntries([...entries().keys()].map(id=>[id,rect(actor(id))]));
        const panels=ext.panel.segments.map(p=>rect(p.surface.actor));
        const area=ext.board.entries.get('calendar').surface;
        const shape={rect:rect(area.actor),target:area.mask?.get_target_size(),zoom:area.mask?.cache.get('zoom')};
        const wp=ext.wallpaper._renderer;
        const row={name,displays,monitors,widgets,panels,shape,texture:wp?[wp._width,wp._height,wp.frameCount]:null,
            generation:ext.wallpaper._generation,source:adapter.wallpaperSource?
            [adapter.wallpaperSource.width,adapter.wallpaperSource.height]:null};
        const clashes=[];
        for(const [id,[x,y,w,h]] of Object.entries(widgets)){
            for(const [other,[a,b,c,d]] of Object.entries(widgets)) {
                if(id<other&&Math.min(x+w,a+c)>Math.max(x,a)&&Math.min(y+h,b+d)>Math.max(y,b))
                    clashes.push([id,other]);
            }
        }
        row.clashes=clashes;
        config.steps.push(row);
        saveState();
        check(s.get_string('positions')===positions,'layout data unchanged '+name);
        check(panels.every(b=>b[2]>0&&b[3]>0),'panel allocated '+name);
        for(const [id,[x,y,w,h]] of Object.entries(widgets)) {
            check(monitors.some(m=>x>=m.x-1&&x+w<=m.x+m.width+1&&y>=m.y-1&&y+h<=m.y+m.height+1),'on display '+id+' '+name);
        }
        if(secondary) {
            const target=monitors.find(m=>m.connector===anchor.connector)??monitors.find(m=>m.primary);
            const [x,y]=widgets.todo;
            check(x>=target.x-1 && x<target.x+target.width && y>=target.y-1&&y<target.y+target.height,'connector restored '+name);
        }
        await shot('display-'+name);
        if(repeats)await shot('card-'+name,widgets.todo.map(Math.round));
        return row;
    };
    const build=(m,scale=1,rotate=0,x=0,primary=true)=>
        [x,0,scale,rotate,primary,[[m.connector,m.mode,{}]]];
    const apply=async(name,layout)=>{
        observer?.mark(name);
        console.log('DWN-APPLY '+name);
        const [serial,connected]=await current();
        check(connected.every(x=>/^Meta-\d+$/.test(x[0][0])),'still virtual '+name);
        try {
            const params=new GLib.Variant('(uua(iiduba(ssa{sv}))a{sv})',[serial,1,layout,{}]);
            await call('ApplyMonitorsConfig',params);
        }catch(e){
            config.skipped.push({name,reason:e.message});saveState();return;
        }
        const row=await take(name);
        check(row.displays.length===layout.length,'count '+name);
        for(const [x,y,scale,t] of layout){
            check(row.displays.some(slot=>slot[0]===x&&slot[1]===y&&Math.abs(slot[2]-scale)<.005&&slot[3]===t),
                'scale and rotation '+name);
        }
    };
    const [first,second]=modes;
    const initial=await take('start');
    for(const zoom of [1,1.25,1.5,1.75,2]) {
        const scale=first.scales.find(v=>Math.abs(v-zoom)<.026);
        const key='scale'+Math.round(zoom*100);
        if(scale===undefined) {
            config.skipped.push({name:key,reason:'unsupported by Mutter virtual monitor'});continue;
        }
        await apply(key,[build(first,scale)]);
        if(detail && zoom===2){
            ctx.setWallpaper('fine-grid.png');
            await until(()=>ext.wallpaper._job,'high density wallpaper requested',2500);
            await until(()=>!ext.wallpaper._job,'high density wallpaper loaded',10000);
            await take('detail');
        }
    }
    await apply('rotate',[build(first,1,1)]);
    if(second) {
        const scale=first.scales.find(v=>Math.abs(v-1.5)<.02)??2;
        await apply('mixed',[build(first,scale),build(second,1,0,Math.round(first.w/scale),false)]);
        await apply('reconnect',[build(first),build(second,1,0,first.w,false)]);
    }
    const restored=logical.map(slot=>[...slot.slice(0,5),slot[5].map(spec=>
        [spec[0],modes.find(m=>m.connector===spec[0]).mode,{}])]);
    await apply('original',restored);
    if(secondary) check(Math.abs(initial.widgets.todo[0]-rect(actor('todo'))[0])<=1,'original anchor exact');
    for(let i=1;i<=repeats;i++){
        await apply('detach'+i,[build(first)]);
        await apply('restore'+i,restored);
        check(rect(actor('todo')).every((n,k)=>Math.abs(n-initial.widgets.todo[k])<=1),
            'same widget rectangle after reconnect '+i);
    }
    observer?.finish();
    finishLabels();
    saveState();
}
