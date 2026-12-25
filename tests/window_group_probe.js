// Test-only signals on a fresh private stage, disconnected before shutdown.
// No real windows, titles, screenshots, machine ids, addresses or paths.
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

export function observe(ctx,mode) {
    const parent=global.window_group;
    const camera=global.stage;
    const signals=[];
    const undo=[];
    const samples=[];
    const points=[];
    let stage='start', start=0, child=null, pending=0;
    const bind=(object,name,fn)=>signals.push([object,object.connect(name,fn)]);
    const record=(kind,trace=false)=>{
        const delta=GLib.get_monotonic_time()-start;
        if(!start||delta>240000||points.length>2400)return;
        const frames=trace?new Error().stack.split('\n').slice(2,9).map(s=>
            (s.split('@')[0]||'<native>').replace(/[^\w<>. -]/g,'').slice(0,50)):[];
        points.push({stage,us:delta,kind,group:parent.has_allocation(),mapped:parent.mapped,
            own:child?.has_allocation()??null,frames});
    };
    if(mode!=='trace') {
        if(!ctx.stock)throw Error('control requires stock compositor');
        child=new Clutter.Actor({name:'test-layer',reactive:false});
        const resize=()=>{
            const screens=Main.layoutManager.monitors;
            child.set_size(Math.max(1,...screens.map(m=>m.x+m.width)),Math.max(1,...screens.map(m=>m.y+m.height)));
        };
        resize();
        parent.add_child(child);
        if(mode==='resize')bind(Main.layoutManager,'monitors-changed',resize);
        if(mode==='idle')bind(Main.layoutManager,'monitors-changed',()=>{
            if(!pending)pending=GLib.idle_add(GLib.PRIORITY_DEFAULT_IDLE,()=>{
                pending=0;resize();return GLib.SOURCE_REMOVE;
            });
        });
    } else if(!ctx.stock)child=ctx.ext.board.adapter.widgetGroup;
    if(!ctx.stock && GLib.getenv('DWN_DETAIL')) {
        for(const [id,entry] of ctx.ext.board.entries){
            const target=entry.surface.view;
            if(!target)continue;
            for(const key of ['_rebuild','preparePlacement','update']){
                const fn=target[key];
                if(typeof fn!=='function')continue;
                target[key]=function(...args){
                    const b=this._bounds;
                    const signature=this._signature;
                    const time=GLib.get_monotonic_time()-start;
                    const ret=fn.apply(this,args);
                    if(start && time<240000 && samples.length<2000)
                        samples.push({stage,id,key,time,signature,next:this._signature,b,box:this._bounds,
                            frames:new Error().stack.split('\n').slice(1,8).map(line=>line.split('@')[0])});
                    return ret;
                };
                undo.push(()=>{delete target[key];});
            }
        }
    }
    for(const [target,key] of [[parent,'group'],[child,'layer'],[Main.layoutManager._backgroundGroup,'wall']]){
        if(!target)continue;
        for(const signal of ['notify::allocation','queue-relayout','stage-views-changed'])
            bind(target,signal,()=>record(key+' '+signal,signal==='queue-relayout'));
    }
    for(const signal of ['before-paint','after-paint'])bind(camera,signal,()=>record(signal));
    bind(Main.layoutManager,'monitors-changed',()=>record('monitors'));
    bind(global.display,'workareas-changed',()=>record('workareas'));
    return {
        mark(name){
            stage=name;
            start=GLib.get_monotonic_time();
            record('request');
        },
        finish(){
            start=0;
            for(const [target,key] of signals.reverse())target.disconnect(key);
            if(pending)GLib.source_remove(pending);
            if(mode!=='trace')child.destroy();
            for(const stop of undo)stop();
            if(samples.length)ctx.save('window-layout-samples',samples);
            ctx.save('window-group',{mode,points});
        },
    };
}
