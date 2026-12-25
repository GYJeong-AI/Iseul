import GLib from 'gi://GLib';
import Clutter from 'gi://Clutter';
import {launch} from './studio.js';
import {devices,normal,now} from './devices.js';
import {capture} from './capture.js';
import {record} from './recording.js';
export async function exercise(ctx) {
    const {dir,check,dest,uuid,s,pause,until,rect,shot}=ctx;
    s.set_string('ui-language','ko');
    const metered=ctx.scenario.startsWith('tabs_rate');
    const film=ctx.scenario.startsWith('tabs_film');
    if(ctx.scenario.endsWith('_light')) s.set_string('app-color-mode','light');
    const io=devices(ctx);
    await io.move(530,590,360);
    await io.move(560,620,410);
    await normal(ctx);
    const root=GLib.get_user_data_dir()+'/gnome-shell/extensions/'+uuid;
    const child=launch(ctx,['/usr/bin/python3','-B',GLib.getenv('DWN_SOURCE')+'/tests/segment_probe.py',root]);
    const pid=Number(child.get_identifier());
    let stopped=false;
    child.wait_async(null,()=>{stopped=true;});
    const actor=await until(()=>stopped || global.get_window_actors().find(a=>a.mapped &&
        a.get_meta_window().get_pid()===pid),'Studio visible');
    await until(()=>stopped || GLib.file_test(dest+'segment-start.json',GLib.FileTest.EXISTS),'initial allocations');
    check(!stopped,'test Studio process live');
    await pause(250);
    const read=name=>JSON.parse(new TextDecoder().decode(GLib.file_get_contents(dest+name+'.json')[1]));
    const data=read('segment-start');
    const [wx,wy]=rect(actor);
    const [tx,ty]=data.origin;
    const point=([x,y,w,h])=>[Math.round(wx+tx+x+w/2),Math.round(wy+ty+y+h/2)];
    const points=data.buttons.map(point);
    const [x,y,w,h]=data.rect;
    const region=[Math.round(wx+x+tx-26),Math.round(wy+y+ty-23),Math.round(w+52),Math.round(h+46)];
    const index=name=>data.values.indexOf(name);
    const light=points[index('light')],dark=points[index('dark')],system=points[index('system')];
    const motion=([a,b])=>io.pointer.notify_absolute_motion(now(),a,b);
    const press=()=>io.button(true),release=()=>io.button(false);
    ctx.save('tab-geometry',{actor:rect(actor),points,region});
    if(!metered)await shot('studio');
    const rounds=metered?5:1;
    const traces={};
    async function observe(name,ms,actions,mark) {
        if(!metered&&!film)return capture(ctx,name,region,ms,actions);
        mark(name);
        const start=now()/1000;
        const input=[],frames=[];
        const hook=global.stage.connect('after-paint',()=>frames.push(now()/1000-start));
        try {
            for(const [delay,label,action] of actions) {
                await pause(Math.max(1,Math.round(delay-(now()/1000-start))));
                input.push({time:now()/1000-start,label});
                if(film&&!label.startsWith('move '))mark(name+' / '+label);
                action();
            }
            await pause(Math.max(20,Math.round(ms-(now()/1000-start))));
            traces[name]={start,input,frames,rows:[{after:now()/1000-start}]};
        } finally {
            global.stage.disconnect(hook);
        }
    }
    const drag=[[100,'begin',press]];
    for(let i=0;i<=22;i++)
        drag.push([218+i*15,'move '+i,()=>motion([Math.round(dark[0]+(system[0]-dark[0])*i/22),dark[1]])]);
    drag.push([620,'end',release]);
    const interact=async mark=>{
      for(let round=0;round<rounds;round++){
        const suffix=round?'-'+round:'';
        await io.move(...dark,270);
        await observe('tap'+suffix,880,[[93,'press dark',press],[190,'release dark',release]],mark);
        if(!metered&&!film) await shot('after-tap');
        await io.move(...dark,120);
        await observe('swipe'+suffix,1290,drag,mark);
        await io.move(...light,150);
        await observe('reverse'+suffix,1150,[[88,'down light',press],[169,'up light',release],
        [214,'aim dark',()=>motion(dark)],[240,'down dark',press],[295,'up dark',release],
        [374,'aim light',()=>motion(light)],[399,'down light',press],[461,'up light',release]],mark);
      }
      if(metered||film) ctx.save('tab-rate',traces);
      await pause(260);
      mark('keyboard');
      await io.key(Clutter.KEY_Right);
      await pause(680);
    };
    if(film)await record(ctx,interact);
    else await interact(()=>{});
    GLib.file_set_contents(dir+'/stop-probe','end');
    await until(()=>stopped,'probe closed');
    check(child.get_successful(),'clean exit');
    const trace=read('segment-trace');
    check(trace.frames.length>20,'GTK paints recorded');
    const last=name=>{
        const record=traces[name]??read(name+'-trace');
        return trace.frames.filter(f=>f.ms<record.start+record.rows.at(-1).after).at(-1);
    };
    check(last('tap').value==='dark' && !last('tap').active,'click settled on dark');
    check(last('reverse').value==='light' && !last('reverse').active,'rapid input settled on light');
    check(s.get_string('theme-color-mode')==='light','cancel after edits left desktop unchanged');
    check(last('swipe').value==='system','drag selects system');
    check(trace.end==='dark','arrow changes selection');
    for(const key of metered?Object.keys(traces):['tap','swipe','reverse']) {
        const t=traces[key]??read(key+'-trace');
        const frames=trace.frames.filter(f=>f.ms>=t.start+t.input.at(-1).time && f.ms<=t.start+t.rows.at(-1).after);
        check(last(key).value===({tap:'dark',swipe:'system',reverse:'light'})[key.split('-')[0]],'landed '+key);
        check(frames.some(f=>f.ring>.5),'landing visible '+key);
        check(frames.at(-1).ring===0 && !frames.at(-1).active && !frames.at(-1).open,'no residual light '+key);
    }
}
