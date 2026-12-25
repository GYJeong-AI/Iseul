// Private Mutter devices. No direct adjustment writes and no capture in the measured phase.
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import {now} from './devices.js';
import {refresh} from './refresh.js';
export {exercise} from './studio_controls.js';

export async function sweep(ctx,io,layout,point,initial,views){
    const {s,save,check,pause,dest}=ctx;
    const hz=await refresh(ctx);
    const names=['glass-radius','glass-blur','glass-tint','glass-refraction','transparency'];
    const initialValues=names.map(k=>s.get_value('common-'+k).deepUnpack());
    // Keep all five rows visible. Do not wheel on a slider or spin button.
    let c=initial;
    const visible=()=>{
        const [,top,,height]=c.scroll;
        return names.every(k=>{
            const [,y,,h]=c['scale/common-'+k];
            return y>=top+3 && y+h<=top+height-3;
        });
    };
    for(let j=0;j<9&&!visible();j++){
        await io.move(...point(c.scroll,.14),90);
        const first=c['scale/common-'+names[0]];
        const direction=first[1]<c.scroll[1]+3?Clutter.ScrollDirection.UP:Clutter.ScrollDirection.DOWN;
        io.pointer.notify_discrete_scroll(now(),direction,Clutter.ScrollSource.WHEEL);
        await pause(360);
        c=await layout('scroll-'+j,true);
    }
    check(visible(),'five actual sliders in the viewport');
    await pause(380);
    c=await layout('tracking','trace');
    check(views.tracking.keys.length===0,'no edits from positioning');
    const samples=[];
    const ms=()=>now()/1000;
    for(const key of names){
        const box=c['scale/common-'+key];
        const duration=1500;
        const wave=f=>.5-.29*Math.cos(f*Math.PI*5);
        const pos=f=>point(box,wave(f));
        await io.move(...pos(0),170);
        const press=ms();
        io.button(true);
        await pause(180);
        const start=ms();
        const events=[];
        while(true){
            const t=ms()-start;
            const [x,y]=pos(Math.min(t/duration,1));
            const sent=now();
            io.pointer.notify_absolute_motion(sent,x,y);
            events.push([sent/1000,x,y]);
            if(t>=duration)break;
            const frame=Math.floor(t*hz/1000)+1;
            await pause(Math.max(1,Math.ceil(frame*1000/hz-(ms()-start))));
        }
        const release=ms();
        io.button(false);
        samples.push({key,box,duration,start,press,release,events});
        await pause(560);
    }
    await pause(160);
    c=await layout('edited','finish');
    save('pointer-source',{hz,samples});
    const client=JSON.parse(new TextDecoder().decode(GLib.file_get_contents(dest+'pointer-client.json')[1]));
    check(client.hz===hz&&hz===120&&client.finished,'final frame and gestures settled');
    const edited=views.edited.keys;
    for(const [i,key] of names.entries()){
        const events=client.events.filter(e=>e[1]===key);
        const values=events.map(e=>e[2]);
        const [min,max]=client.ranges[key];
        const last=(client.final[key]-min)/(max-min);
        check(edited.includes('common-'+key)&&values.length>7,'real GtkScale changes '+key);
        check(Math.max(...values)-Math.min(...values)>.42*(max-min),'full drag range '+key);
        check(last>.65&&last<.97&&client.frames.at(-1)[4][i]===client.final[key],'final drag position '+key);
    }
    await io.click(point(c.cancel));
    await pause(670);
    await layout('cancelled',true);
    check(!views.cancelled.keys.length,'discarded all gestures');
    check(names.every((k,i)=>initialValues[i]===s.get_value('common-'+k).deepUnpack()),'no committed material changes');
}
