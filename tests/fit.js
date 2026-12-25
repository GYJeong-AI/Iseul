// Compare the actual GTK hit areas to placed Shell actors. Includes changes
// initiated in both directions and an edit with true virtual input.
import GLib from 'gi://GLib';
import {devices,normal} from './devices.js';
import {launch} from './studio.js';
export async function exercise(ctx){
    const {s,ext,dim,dir,dest,actor,entries,rect,check,shot,save,uuid,until,pause}=ctx;
    const io=devices(ctx);
    const baseline=!!GLib.getenv('DWN_DETAIL');
    await io.move(1160,670,240);
    await normal(ctx);
    s.set_string('ui-language','ko');
    s.set_string('app-color-mode','light');
    await pause(380);
    const root=GLib.get_user_data_dir()+'/gnome-shell/extensions/'+uuid;
    const probe=GLib.getenv('DWN_SOURCE')+'/tests/tour_probe.py';
    const child=launch(ctx,['/usr/bin/python3','-B',probe,root,...(baseline?['fit']:[])]);
    let stopped=false;
    child.wait_async(null,(p,r)=>{p.wait_finish(r);stopped=true;});
    const win=await until(()=>stopped||global.get_window_actors().find(a=>a.mapped&&
            a.get_meta_window().get_pid()===Number(child.get_identifier())),'studio',16000);
    check(!stopped,'opened Studio');
    const flag=dir+'/tour-request';
    async function layout(){
        GLib.file_set_contents(flag,'1');
        await until(()=>stopped||!GLib.file_test(flag,GLib.FileTest.EXISTS),'control positions',5000);
        if(stopped)throw Error('Studio exited');
        return JSON.parse(new TextDecoder().decode(GLib.file_get_contents(dir+'/tour-view.json')[1]));
    }
    const results=[];
    async function compare(name){
        await pause(820);
        const page=await layout();
        const {view,hits,display}=page;
        const out=ext.board.adapter.getMonitors().find(m=>m.connector===display.connector)??ext.board.adapter.getMonitors()[0];
        const [left,top,w,h]=view;
        const scale=Math.min(w/display.width,h/display.height);
        const sizes={},errors={};
        for(const [k,item] of entries()){
            const pos=ext.board.positions.find(p=>p.id===k);
            if(pos.monitor!==out.index){
                check(!hits[k],'other screen '+k);
                continue;
            }
            const [x,y,aw,ah]=rect(actor(k));
            sizes[k]=[x-out.x,y-out.y,aw,ah];
            check(!!hits[k],'represented '+k+' / '+name);
            const values=hits[k].map((n,i)=>(n-(i===0?left:i===1?top:0))/scale);
            errors[k]=values.map((n,i)=>Math.round(1000*(n-sizes[k][i]))/1000);
        }
        const worst=Math.max(...Object.values(errors).flat().map(x=>Math.abs(x)));
        results.push({name,page,sizes,out,errors,worst});
        save('fit',results);
        await shot(name);
        if(!baseline){
            check(page.measured && page.exact,'active measured display layout / '+name);
            check(worst<=1,'within one logical pixel '+name+' / '+worst);
        }
        return page;
    }
    const point=(page,key,dx=0,dy=0)=>{
        const box=page.controls[key], [x,y]=rect(win);
        return [Math.round(x+page.origin[0]+box[0]+box[2]/2+dx),
                Math.round(y+page.origin[1]+box[1]+box[3]/2+dy)];
    };
    async function click(label) {
        const page=await layout();
        const [x,y]=point(page,label);
        await io.move(x,y,132); io.button(true);
        await pause(87);io.button(false);
        await pause(562);
    }
    try {
        await compare('home-initial');
        check((await layout()).keys.length===0,'snapshot never dirties draft');
        s.set_string('folders-locations','[]');
        s.set_boolean('storage-show-detail',false);
        s.set_boolean('network-show-graph',false);
        await compare('home-compact');
        s.set_double('widget-scale',.9);
        s.set_boolean('storage-show-detail',true);
        s.set_boolean('network-show-graph',true);
        await compare('home-scaled');
        await click('switch/music-visible');
        check(!s.get_boolean('music-visible')&&(await layout()).keys.includes('music-visible'),'unsaved add');
        await click('apply');
        check(s.get_boolean('music-visible'),'saved add');
        const page=await compare('home-seven');
        const [ax,ay,cw,ch]=page.hits.calendar;
        const [, ,pw,ph]=page.controls.preview;
        const [x,y]=point(page,'preview',ax+cw*.5-pw*.5,ay+ch*.5-ph*.5);
        const [left,top,w,h]=page.area;
        const dx=left+w*.61-ax,dy=top+h*.58-ay;
        const before=s.get_string('positions');
        await io.move(x,y,216);
        io.button(true);
        await pause(124);
        for(let i=1;i<=18;i++)
            await io.move(Math.round(x+dx*i/18),Math.round(y+dy*i/18),22);
        io.button(false);
        await pause(480);
        const moved=await layout();
        check(moved.keys.includes('positions') && before===s.get_string('positions'),'drag changes only draft');
        await shot('home-drag');
        await click('apply');
        await until(()=>before!==s.get_string('positions'),'anchor saved');
        await compare('home-drop');
        check((await layout()).keys.length===0,'clean after commit');
        win.get_meta_window().delete(global.display.get_current_time_roundtrip?.() || (Math.floor(GLib.get_monotonic_time()/1000)>>>0) || 1);
        await until(()=>stopped,'closed app',7000);
        check(child.get_successful(),'clean shutdown');
    }finally{
        if(!stopped)child.force_exit();
        io.close();
    }
}
