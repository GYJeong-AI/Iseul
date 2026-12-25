// A read-only probe returns accessible control locations, never dispatches actions.
import GLib from 'gi://GLib';
import {devices, normal} from './devices.js';
import {launch} from './studio.js';
export async function client(ctx) {
    const {s,dir,save,rect,check,shot,uuid,until,pause}=ctx;
    const io=devices(ctx);
    await io.move(416,678,240);
    await normal(ctx);
    s.set_string('ui-language','ko');
    s.set_string('app-color-mode',GLib.getenv('DWN_DETAIL')?'dark':'light');
    await pause(400);
    const root=GLib.get_user_data_dir()+'/gnome-shell/extensions/'+uuid;
    const probe=GLib.getenv('DWN_SOURCE')+'/tests/tour_probe.py';
    const child=launch(ctx,['/usr/bin/python3','-B',probe,root]);
    let stopped=false;
    child.wait_async(null,(p,r)=>{p.wait_finish(r);stopped=true;});
    const win=await until(()=>stopped||global.get_window_actors().find(a=>a.mapped &&
        a.get_meta_window().get_pid()===Number(child.get_identifier())),'studio',18000);
    check(!stopped,'settings window opened');
    const flag=dir+'/tour-request';
    const log=[];
    async function page(name=null) {
        GLib.file_set_contents(flag,'1');
        await until(()=>stopped||!GLib.file_test(flag,GLib.FileTest.EXISTS),'reading client',6000);
        if(stopped)throw Error('Studio stopped during interaction');
        const result=JSON.parse(new TextDecoder().decode(GLib.file_get_contents(dir+'/tour-view.json')[1]));
        if(name){
            log.push({name,...result});
            save('pages',log);
            await shot(name);
        }
        return result;
    }
    function point(tree,key,sub=null) {
        const [ox,oy]=rect(win);
        const box=tree.controls[key];
        if(!box)throw Error('Control not mapped '+key);
        const [x,y,w,h]=box;
        const [l,t,a,b]=sub??[0,0,w,h];
        return [Math.round(ox+tree.origin[0]+x+l+a/2), Math.round(oy+tree.origin[1]+y+t+b/2)];
    }
    async function click(key,wait=440) {
        const before=await page();
        await io.click(point(before,key));
        await pause(wait);
    }
    async function close(){
        win.get_meta_window().delete(global.display.get_current_time_roundtrip?.() || (Math.floor(GLib.get_monotonic_time()/1000)>>>0) || 1);
        await until(()=>stopped,'Studio close',8000);
        check(child.get_successful(),'clean shutdown');
    }
    function release(){if(!stopped)child.force_exit();io.close();}
    await pause(900);
    return {io,page,point,click,close,release,win};
}
