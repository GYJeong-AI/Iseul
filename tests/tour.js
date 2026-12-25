// Only virtual devices trigger interactions. The separate probe reports
// client-side bounds, current page and edit state without calling handlers.
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {record} from './recording.js';
import {devices,normal,now} from './devices.js';
import {launch} from './studio.js';
import {Player} from './mpris.js';

export async function exercise(ctx){
    const {dir,ext,s,check,shot,actor,rect,entries,until,pause,save,uuid}=ctx;
    const io=devices(ctx);
    const player=new Player('Shore');
    let child=null,stopped=false,win=null;
    const flag=dir+'/tour-request';
    const layouts=[];
    const root=GLib.get_user_data_dir()+'/gnome-shell/extensions/'+uuid;
    async function layout(){
        GLib.file_set_contents(flag,'1');
        await until(()=>stopped||!GLib.file_test(flag,GLib.FileTest.EXISTS),'mapped controls');
        if(stopped)throw Error('test client stopped');
        const tree=JSON.parse(new TextDecoder().decode(GLib.file_get_contents(dir+'/tour-view.json')[1]));
        layouts.push(tree);
        save('tour-layouts',layouts);
        return tree;
    }
    const smooth=t=>t*t*(3-2*t);
    const follow=async (x,y,duration)=>{
        const [a,b]=global.get_pointer();
        const start=now();
        let t;
        do{
            t=Math.min(1,(now()-start)/(1e3*duration));
            await io.move(Math.round(a+(x-a)*smooth(t)),Math.round(b+(y-b)*smooth(t)),12);
        }while(t<1);
        await pause(83);
    };
    const point=(tree,k)=>{
        const [wx,wy]=rect(win);
        const [tx,ty]=tree.origin;
        if(!tree.controls[k])throw Error('not mapped '+tree.page+' '+k);
        const [x,y,w,h]=tree.controls[k];
        const cx=x+w/2,cy=y+h/2;
        if(cx<0||cx>tree.size[0]||cy<0||cy>tree.size[1])throw Error('outside window '+k+' at '+cx+' '+cy);
        return [Math.round(wx+tx+cx),Math.round(wy+ty+cy)];
    };
    try{
        s.set_string('ui-language','ko');
        s.set_string('app-color-mode','light');
        await io.move(395,680,270);
        await io.move(506,602,290);
        await normal(ctx);
        await pause(480);
        await record(ctx,async mark=>{
            const activate=async k=>{
                const t=await layout();
                const [x,y]=point(t,k);
                await follow(x,y,267);
                mark(k,{x,y,page:t.page});
                io.button(true);
                await pause(94);
                io.button(false);
                await pause(494);
            };
            mark('desktop');
            await shot('desktop-start');
            await pause(380);
            mark('open');
            child=launch(ctx,['/usr/bin/python3','-B',GLib.getenv('DWN_SOURCE')+'/tests/tour_probe.py',root]);
            const pid=Number(child.get_identifier());
            child.wait_async(null,(p,r)=>{p.wait_finish(r);stopped=true;});
            win=await until(()=>stopped||global.get_window_actors().find(a=>a.mapped&&
                a.get_meta_window().get_pid()===pid),'studio',13000);
            check(!stopped,'mapped Studio');
            // Mutter can dispose the actor a paint before the process-exit
            // callback runs. Do not query a destroyed window from after-paint.
            win.connect('destroy',()=>{win=null;});
            await pause(980);
            check((await layout()).page==='home','default page');
            mark('home-ready');
            await shot('home');
            await activate('theme-style/classic');
            check((await layout()).material==='classic'&&s.get_string('theme-style')==='liquid','local material preview');
            await shot('classic-preview');
            await activate('theme-style/liquid');
            await activate('theme-color-mode/dark');
            check((await layout()).mode==='dark'&&s.get_string('theme-color-mode')==='light','local dark preview');
            await activate('cancel');
            check(!(await layout()).keys.length&&s.get_string('theme-color-mode')==='light','cancel restored local theme');
            await follow(615,420,350);
            mark('search');
            await io.key(Clutter.KEY_f,Clutter.KEY_Control_L);
            await pause(155);
            await io.text('calendar');
            await pause(665);
            await shot('search');
            await io.key(Clutter.KEY_Down);
            await pause(218);
            await io.key(Clutter.KEY_Return);
            await pause(650);
            check((await layout()).page==='calendar','selected result with keyboard');
            await shot('calendar-page');
            mark('scroll-to-linked');
            for(let i=0;i<18;i++){
                const t=await layout();
                const [x,y,w,h]=t.controls.scroll;
                const [ax,ay,aw,ah]=t.controls['calendar-linked'];
                if(ay>=y+10&&ay+ah<=y+h-10) break;
                if(!i)await follow(...point(t,'scroll'),320);
                io.pointer.notify_discrete_scroll(now(),ay<y?Clutter.ScrollDirection.UP:Clutter.ScrollDirection.DOWN,
                    Clutter.ScrollSource.WHEEL);
                await pause(121);
            }
            await pause(485);
            const prev=(await layout()).linked.includes('calendar');
            await activate('calendar-linked');
            check((await layout()).linked.includes('calendar')!==prev,'local appearance link');
            await shot('calendar-material');
            await activate('calendar-linked');
            check((await layout()).linked.includes('calendar')===prev,'restored link');
            await activate('switch/music-visible');
            check(!s.get_boolean('music-visible'),'sidebar change not yet saved');
            await activate('apply');
            await until(()=>s.get_boolean('music-visible')&&entries().get('music')?.tile.playing,'Playing music');
            check(!(await layout()).keys.length,'saved all and received MPRIS metadata');
            mark('return-home');
            await io.key(Clutter.KEY_Home,Clutter.KEY_Alt_L);
            await pause(600);
            check((await layout()).page==='home','home shortcut');
            await shot('applied-seven');
            mark('close');
            await io.key(Clutter.KEY_w,Clutter.KEY_Control_L);
            await until(()=>stopped,'Studio exited');
            check(child.get_successful(),'normal exit');
            await pause(865);
            await shot('seven');
            const cal=entries().get('calendar');
            const old=s.get_string('positions');
            const neighbors=()=>Object.fromEntries([...entries()].filter(([id])=>id!=='calendar')
                .map(([id])=>[id,rect(actor(id)).slice(0,2)]));
            const adjacent=neighbors();
            const [x,y]=io.point(cal.tile.title);
            const [a,b]=rect(actor('calendar'));
            await follow(x,y,530);
            mark('hold-calendar');
            io.button(true);
            await pause(s.get_int('drag-hold-ms')+132);
            check(cal.drag.active,'long press starts grab');
            mark('move-calendar');
            await follow(x+54,y+192,678);
            await follow(x,y+155,454);
            check(old===s.get_string('positions'),'no write during motion');
            mark('drop-calendar');
            io.button(false);
            await pause(650);
            const [c,d]=rect(actor('calendar'));
            check(!cal.drag.active&&c===a&&Math.abs(d-b-155)<=1&&old!==s.get_string('positions'),'one position committed');
            const moved=neighbors();
            save('neighbors',{adjacent,moved});
            check(Object.keys(adjacent).length===6&&Object.keys(adjacent).every(id=>
                JSON.stringify(adjacent[id])===JSON.stringify(moved[id])),'six neighbors remain at their positions');
            await shot('repositioned');
            const quick=Main.panel.statusArea.quickSettings;
            await follow(...io.point(quick),585);
            mark('show-quick-settings');
            await io.click(quick);
            await until(()=>quick.menu.isOpen,'quick menu');
            await pause(800);
            await shot('quick-settings');
            mark('dismiss-quick-settings');
            await io.key(Clutter.KEY_Escape);
            await until(()=>!quick.menu.isOpen,'menu dismissed');
            await follow(901,664,539);
            await pause(550);
            check(ext.errors.size===0,'no extension errors');
        },()=>({
            calendar:rect(actor('calendar')),
            dragging:entries().get('calendar').drag.active,
            quick:Main.panel.statusArea.quickSettings.menu.isOpen,
            studio:!stopped && !!win?.mapped,
        }));
    }finally{
        if(child&&!stopped)child.force_exit();
        player.destroy();
        io.close();
    }
}
