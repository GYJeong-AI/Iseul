import GLib from 'gi://GLib';
import {devices,normal} from './devices.js';
import {Player} from './mpris.js';

export async function exercise(ctx){
    const {s,actor,entries,rect,shot,check,until,pause,save}=ctx;
    const io=devices(ctx);
    const music=new Player('Shore');
    const path=[];
    const boxes=()=>Object.fromEntries([...entries().keys()].map(k=>[k,rect(actor(k)).map(Math.round)]));
    let watch=0;
    try{
        s.set_string('ui-language','ko');
        s.set_boolean('music-visible',true);
        await io.move(535,420,250);
        await io.move(473,633,410);
        await normal(ctx);
        await until(()=>entries().get('music')?.tile.playing,'music');
        await pause(600);
        const home=boxes();
        const saved=s.get_string('positions');
        const pausePoint=name=>{
            path.push({name,t:GLib.get_monotonic_time()/1e3,boxes:boxes()});
            save('relocate',path);
        };
        const place=async(name,id,dx,dy)=>{
            const e=entries().get(id);
            const [x,y]=io.point(e.tile.title);
            const [a,b]=rect(actor(id));
            const before=s.get_string('positions');
            await io.move(x,y,100);
            io.button(true);
            await pause(s.get_int('drag-hold-ms')+188);
            check(e.drag.active,'grab '+name);
            await io.move(x+dx,y+dy,104);
            check(before===s.get_string('positions'),'uncommitted '+name);
            io.button(false);
            await pause(650);
            const [c,d]=rect(actor(id));
            check(Math.abs((c-a)-dx)<=1&&Math.abs((d-b)-dy)<=1,'anchor '+name);
            pausePoint(name);
            await shot(name);
        };
        pausePoint('start');
        await shot('initial-board');
        watch=global.stage.connect('after-paint',()=>path.push({t:GLib.get_monotonic_time()/1e3,boxes:boxes()}));
        await place('free','calendar',0,155);
        await place('blocked','calendar',home.folders[0]-home.calendar[0],-155);
        s.set_string('positions',saved);
        await pause(610);
        pausePoint('reset');
        const tags=path.filter(r=>r.name);
        const changed=b=>Object.keys(home).filter(k=>k!=='calendar'&&
            (home[k][0]!==b[k][0]||home[k][1]!==b[k][1]));
        const [initial,clear,blocked,back]=tags;
        const moved=changed(blocked.boxes);
        const points=new Set(path.filter(p=>p.t>=clear.t&&p.t<=blocked.t)
            .map(f=>f.boxes.folders.slice(0,2).join(',')));
        const stats={clear:changed(clear.boxes),blocked:moved,points:points.size,reset:changed(back.boxes)};
        save('reflow',stats);
        check(!stats.clear.length,'all six bystanders still on clear drop');
        check(moved.length===2&&moved.includes('folders')&&moved.includes('network'),'only occupied automatic slots move');
        check(points.size>=5,'continuous reflow');
        check(Object.keys(JSON.parse(s.get_string('positions'))).length===0,'no artificial anchors');
        check(!stats.reset.length,'return to exact original positions');
        s.set_boolean('motion-enabled',false);
        await pause(155);
        const start=path.length;
        await place('instant','calendar',home.folders[0]-home.calendar[0],0);
        const frames=new Set(path.slice(start).map(p=>p.boxes.folders.slice(0,2).join(',')));
        check(frames.size===2,'disabled motion instant response');
    }finally{
        if(watch)global.stage.disconnect(watch);
        music.destroy();
        io.close();
    }
}
