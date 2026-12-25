// Change the geometry of disposable virtual outputs while the app is OPEN.
// One explicit anchor must remain on the same connector through each change.
import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {client} from './client.js';
import {labelStage} from './display.js';

export async function exercise(ctx){
    const {s,ext,check,pause,until,save,actor,rect}=ctx;
    const {board}=ext;
    const {adapter}=board;
    const proxy=await until(()=>adapter._displayConfig,'display service');
    const call=(method,params=null)=>new Promise((resolve,reject)=>{
        proxy.call(method,params,Gio.DBusCallFlags.NONE,6000,null,(p,r)=>{
            try{resolve(p.call_finish(r).deepUnpack());}catch(e){reject(e);}
        });
    });
    const current=()=>call('GetCurrentState');
    const [,physical,original]=await current();
    check(GLib.getenv('DWN_LAB')+'/runtime'===GLib.get_user_runtime_dir() &&
        GLib.getenv('DBUS_SYSTEM_BUS_ADDRESS')===GLib.getenv('DBUS_SESSION_BUS_ADDRESS') &&
        physical.length===2 && physical.every(x=>/^Meta-\d+$/.test(x[0][0])),'two private virtual monitors');
    const modes=physical.map(([spec,available])=>{
        const [mode,w,h,hz,preferred,scales]=available.find(v=>v[6]['is-current']?.deepUnpack())??available[0];
        return {connector:spec[0],mode,w,h,hz,preferred,scales};
    }).sort((a,b)=>b.w-a.w);
    const [first,second]=modes;
    const build=(m,x=0,scale=1,rotation=0,primary=true)=>
        [x,0,scale,rotation,primary,[[m.connector,m.mode,{}]]];
    const restored=original.map(slot=>[...slot.slice(0,5),slot[5].map(spec=>
        [spec[0],modes.find(m=>m.connector===spec[0]).mode,{}])]);
    const secondary=adapter.getMonitors().find(m=>!m.primary);
    board.move(actor('todo'),secondary.workArea.x+108,secondary.workArea.y+72);
    board.save('todo',actor('todo'));
    await pause(490);
    const anchors=s.get_string('positions');
    const {page,io,click,close,release}=await client(ctx);
    const finishLabels=labelStage();
    const results=[];
    async function compare(name) {
        await pause(1180);
        const screens=adapter.getMonitors();
        const t=await page(name);
        const checks={},errors=[];
        for (const screen of screens){
            const index=t.outputs.findIndex(d=>d.connector===screen.connector);
            if(index<0){errors.push('missing '+screen.connector);continue;}
            const out=t.outputs[index];
            if(out.width!==screen.width||out.height!==screen.height)
                errors.push('stale size '+screen.connector);
            if(!t.liveAreas[index])errors.push('missing work area '+screen.connector);
        }
        if(t.outputs.length!==screens.length)errors.push('wrong output count');
        const mon=screens.find(m=>m.connector===t.display.connector);
        if(mon) {
            const scale=Math.min(t.view[2]/mon.width,t.view[3]/mon.height);
            for(const p of board.positions) {
                const hit=t.hits[p.id];
                if(p.monitor!==mon.index){
                    if(hit)errors.push('foreign '+p.id);
                    continue;
                }
                if(!hit){errors.push('missing card '+p.id);continue;}
                const [x,y,w,h]=rect(actor(p.id));
                const actual=[x-mon.x,y-mon.y,w,h];
                const predicted=hit.map((v,i)=>(v-(i<2?t.view[i]:0))/scale);
                const delta=Math.max(...predicted.map((v,i)=>Math.abs(v-actual[i])));
                checks[p.id]=Math.round(delta*1e3)/1e3;
                if(delta>1.01)errors.push('offset '+p.id);
            }
        }else errors.push('stale selection');
        const unchanged=anchors===t.saved && t.draft===t.saved;
        if(!unchanged)errors.push('data changed');
        results.push({name,screens,selected:t.display,gtk:t.outputs,checks,errors,unchanged});
        save('dual',results);
        check(unchanged,'connector preserved '+name);
        return t;
    }
    async function apply(name,layout) {
        const [serial,connected]=await current();
        check(connected.length===2&&connected.every(x=>/^Meta-\d+$/.test(x[0][0])),'temporary devices '+name);
        await call('ApplyMonitorsConfig',new GLib.Variant('(uua(iiduba(ssa{sv}))a{sv})',[serial,1,layout,{}]));
        await pause(720);
        return compare(name);
    }
    async function choose(index,name) {
        await click('display',270);
        await io.key(Clutter.KEY_Home);
        if(index)await io.key(Clutter.KEY_End);
        await io.key(Clutter.KEY_Return);
        const p=await compare(name);
        check(p.display.index===index,'user selected '+name);
    }
    try {
        const b=await compare('initial');
        const remote=b.outputs.findIndex(m=>m.connector===secondary.connector);
        check(remote>=0,'second monitor offered');
        await choose(remote,'secondary');
        await choose(1-remote,'primary');
        const factor=first.scales.find(v=>Math.abs(v-1.5)<.026)??2;
        await apply('mixed',[build(first,0,factor),build(second,Math.round(first.w/factor),1,0,false)]);
        await apply('portrait',[build(first,0,1,1),build(second,first.h,1,0,false)]);
        await apply('one-display',[build(first)]);
        await apply('reattached',[build(first),build(second,first.w,1,0,false)]);
        await apply('other-primary',[build(first,0,1,0,false),build(second,first.w)]);
        await apply('restored',restored);
        check(results.every(r=>!r.errors.length),'layout tracks all changes while open');
        await close();
    } finally{finishLabels();release();}
}
