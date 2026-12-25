import GLib from 'gi://GLib';
import Clutter from 'gi://Clutter';
import {launch} from './studio.js';
import {devices,normal} from './devices.js';
import {record} from './recording.js';

export async function exercise(ctx){
    const {s,uuid,dir,save,rect,shot,check,pause,until,ext}=ctx;
    const fixture=GLib.getenv('DWN_NAMES')?'ko':'en';
    const io=devices(ctx);
    await io.move(460,440,320);
    await normal(ctx);
    const root=GLib.get_user_data_dir()+'/gnome-shell/extensions/'+uuid;
    s.set_string('ui-language',fixture);
    s.set_string('app-color-mode','dark');
    s.set_string('theme-color-mode','dark');
    await pause(300);
    const cmd=['/usr/bin/python3','-B',GLib.getenv('DWN_SOURCE')+'/tests/tour_probe.py',root];
    const proc=launch(ctx,cmd);
    let stopped=false;
    proc.wait_async(null,()=>{stopped=true;});
    const win=await until(()=>stopped||global.get_window_actors().find(a=>a.mapped&&
        a.get_meta_window().get_pid()===Number(proc.get_identifier())),'settings window',12000);
    check(!stopped,'settings running');
    const measures={};
    const layout=async (name,settled=false)=>{
        const request=dir+'/tour-request';
        GLib.file_set_contents(request,typeof settled==='string'?settled:settled?'settled':'1');
        await until(()=>!GLib.file_test(request,GLib.FileTest.EXISTS),'GTK bounds '+name);
        const tree=JSON.parse(new TextDecoder().decode(GLib.file_get_contents(dir+'/tour-view.json')[1]));
        const [wx,wy]=rect(win);
        const [dx,dy]=tree.origin;
        const c=Object.fromEntries(Object.entries(tree.controls).map(([key,[x,y,w,h]])=>
            [key,[Math.round(wx+dx+x),Math.round(wy+dy+y),Math.round(w),Math.round(h)]]));
        const aligned=(a,b)=>Math.abs(a[0]-b[0])<=1&&Math.abs(a[0]+a[2]-b[0]-b[2])<=1;
        const bars=c['theme-style']&&c['theme-color-mode']?aligned(c['theme-style'],c['theme-color-mode']):null;
        const scales=c['scale/common-glass-blur']&&c['scale/common-glass-radius']?
            aligned(c['scale/common-glass-blur'],c['scale/common-glass-radius']):null;
        measures[name]={c,bars,scales,frame:rect(win),keys:tree.keys,page:tree.page,size:tree.size,pages:tree.pages,fading:tree.fading};
        save('bounds',measures);
        if(!ctx.reference&&bars!==null)check(bars,'aligned segmented rows '+name);
        if(!ctx.reference&&scales!==null)check(scales,'aligned sliders '+name);
        return c;
    };
    const point=([x,y,w,h],f=.5)=>[Math.round(x+w*f),Math.round(y+h*.5)];
    const take=async name=>{
        await pause(450);
        const r=await layout(name,true);
        check(!measures[name].fading,'transition settled '+name);
        if(name.startsWith('material-')) check(measures[name].page==='appearance','actual appearance page '+name);
        await pause(80);  // allow the client commit to reach the compositor
        await shot(name);
        return r;
    };
    await pause(1000);
    const home=await take('home-dark');
    const show=async page=>{
        const task=launch(ctx,['/usr/bin/python3','-B',root+'/studio/main.py','--page='+page],page+'.log');
        await new Promise(done=>task.wait_async(null,done));
        check(task.get_successful(),'navigate '+page);
        await pause(480);
    };
    if(ctx.scenario==='page_motion'){
        const visit=async (key,mark,delay)=>{
            const target=point(home['nav/'+key],.36);
            await io.move(...target,70);
            mark(key);
            io.button(true);
            await pause(36);
            io.button(false);
            await pause(delay);
        };
        // Cold and repeat visits. Use only the real navigation rows, well
        // inside the label area, never the adjacent visibility switches.
        await record(ctx,async mark=>{
            for(const [key,delay] of [['appearance',1450],['calendar',940],['storage',810],['home',810],
                    ['appearance',830],['todo',68],['calendar',54],['appearance',900]]){
                await visit(key,mark,delay);
                if(delay>500){
                    const id=key+'-'+Object.keys(measures).length;
                    await layout(id);
                    const sample=measures[id];
                    check(sample.page===key&&!sample.fading&&sample.pages===1,'single active page '+id);
                }
            }
        });
        await take('material-dark');
        check(!measures['material-dark'].keys.length,'no switch activated while navigating');
        await io.key(Clutter.KEY_w,Clutter.KEY_Control_L);
        await until(()=>stopped,'motion test stopped');
        check(proc.get_successful(),'clean close');
        io.close();
        return;
    }
    if(home['nav/appearance'])await io.click(point(home['nav/appearance']));
    else await show('appearance');
    const c=await take('material-dark');
    const scale=c['scale/common-glass-radius'];
    const thumb=c['switch/calendar-visible'];
    check(scale&&thumb&&c['theme-color-mode/light'],'access controls');
    if(ctx.scenario==='studio_pointer'){
        const {sweep}=await import('./studio_pointer.js');
        try{
            await sweep(ctx,io,layout,point,c,measures);
            await io.key(Clutter.KEY_w,Clutter.KEY_Control_L);
            await until(()=>stopped,'settings closed');
            check(proc.get_successful(),'clean pointer close');
        }finally{io.close();}
        return;
    }
    if(scale[1]+scale[3]>rect(win)[1]+rect(win)[3]-15){
        await io.key(Clutter.KEY_w,Clutter.KEY_Control_L);
        await until(()=>stopped,'close narrow');
        return;
    }
    const run=async mark=>{
        await io.move(...point(thumb));
        mark('switch-off');
        await io.click(point(thumb));
        await pause(360);
        await shot('off');
        mark('switch-on');
        await io.click(point(thumb));
        await pause(380);
        await io.move(...point(scale,.32),180);
        mark('drag');
        io.button(true);
        await pause(180);
        for(let i=0;i<=32;i++)await io.move(...point(scale,.32+i*.015),16);
        await pause(150);
        await shot('drag');
        mark('release');
        io.button(false);
        await pause(400);
        const after=await layout('edited');
        check(measures.edited.keys.includes('common-glass-radius'),'GtkScale edited draft');
        await io.key(Clutter.KEY_Left);
        await pause(165);
        mark('segment');
        await io.click(point(after['theme-color-mode/light']));
        await pause(530);
        await take('desktop-light');
        mark('cancel');
        await io.click(point(after.cancel));
        await pause(540);
    };
    if(GLib.getenv('DWN_CAPTURE'))await record(ctx,run);
    else await run(()=>{});
    await layout('cancelled');
    check(!measures.cancelled.keys.length,'cancel restored all drafts');
    check(s.get_string('theme-color-mode')==='dark'&&s.get_boolean('calendar-visible'),'no settings written');
    s.set_string('app-color-mode','light');
    await pause(740);
    await take('material-light');
    if(GLib.getenv('DWN_DETAIL')){
        s.set_string('app-color-mode','dark');
        s.set_string('terminal-style','liquid');
        s.set_int('terminal-header-transparency',25);
        await pause(520);
        await show('terminal');
        await take('terminal-preview');
    }
    await show('wallpaper');
    await take('paper');
    await io.key(Clutter.KEY_w,Clutter.KEY_Control_L);
    await until(()=>stopped,'settings closed');
    check(proc.get_successful(),'clean close');
    io.close();
}
