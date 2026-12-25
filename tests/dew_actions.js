// Real input in the disposable Wayland session only. Never redirects keys
// to an existing browser or queries the account accessibility broker.
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import Gio from 'gi://Gio';
import St from 'gi://St';
import GLib from 'gi://GLib';
import Clutter from 'gi://Clutter';
import {now} from './devices.js';

const K=Clutter;
const ctrl=K.KEY_Control_L,shift=K.KEY_Shift_L;
const frame=win=>{
    const {x,y,width,height}=win.get_frame_rect();
    return [x,y,width,height];
};
const sameSize=(a,b)=>Math.abs(a[2]-b[2])<3 && Math.abs(a[3]-b[3])<3;

// Probe outside Shell so walking a newly opened menu never stalls its UI.
async function accessible() {
    const probe=Gio.Subprocess.new(['/usr/bin/python3','-I','-B',
        GLib.getenv('DWN_SOURCE')+'/tests/dew_actions.py','--probe'],
        Gio.SubprocessFlags.STDOUT_PIPE|Gio.SubprocessFlags.STDERR_PIPE);
    const alarm=GLib.timeout_add(0,4500,()=>{probe.force_exit();return GLib.SOURCE_REMOVE;});
    try {
        return await new Promise(resolve=>probe.communicate_utf8_async(null,null,(p,r)=>{
            try {
                const [,out,err]=p.communicate_utf8_finish(r);
                resolve(p.get_successful()?JSON.parse(out):{rows:[],error:err.slice(-600)});
            } catch (error) {resolve({rows:[],error:error.message});}
        }));
    } finally {
        if(GLib.MainContext.default().find_source_by_id(alarm))
            GLib.source_remove(alarm);
    }
}

export async function exercise(ctx,win) {
    const {io,dir,check,pause,until,shot,save}=ctx;
    check(GLib.getenv('DWN_DEW_PLAN')==='actions' && GLib.getenv('DWN_PRIVATE_DAEMON')==='1' &&
        GLib.get_home_dir()===dir+'/user' && GLib.get_user_runtime_dir()===dir+'/runtime' &&
        GLib.getenv('DBUS_SESSION_BUS_ADDRESS')?.startsWith('unix:path='+dir+'/session-bus') &&
        GLib.file_test(dir+'/user/lab-profile/user.js',GLib.FileTest.IS_REGULAR),
        'private action display, browser profile and accessibility bus');
    const screen=Main.layoutManager.primaryMonitor;
    const nova=!!GLib.getenv('DWN_FIREFOX_BIN');
    const matches=()=>global.get_window_actors().filter(a=>a.mapped)
        .map(a=>a.get_meta_window()).filter(w=>/firefox/i.test(w?.get_wm_class()??''));
    const main=()=>matches().includes(win);
    const title=w=>w?.get_title()?.slice(0,128)??'';
    const page=()=>title(win).includes(ctx.pageTitle??'Desktop Widgets');
    const desktop=()=>[screen.x,screen.y,screen.width,screen.height];
    check(main() && page() && screen.width>=1280 && screen.height>=800,
        'action browser visible with single offline page');
    const expected=frame(win);
    const start=now();
    const clock=()=>Math.round((now()-start)/100)/10;
    const log={rows:[],events:[],results:[],screen:desktop(),initial:expected};
    const store=()=>save('dew-actions',log);
    const event=(tag,more={})=>log.events.push({tag,ms:clock(),...more});
    const result=(tag,ok,detail)=>{
        log.results.push({tag,ok,detail});store();
    };
    const waitFor=async (test,ms=3300)=>{
        try {return await until(test,'action',ms);}
        catch{return false;}
    };
    const snap=async (tag,{probe=false,whole=false,delay=280}={})=>{
        await pause(delay);
        const f=main()?frame(win):expected;
        let region=desktop();
        if(!whole) {
            const [x,y,w,h]=f;
            const left=Math.max(x,screen.x),top=Math.max(y,screen.y);
            region=[left,top,Math.min(x+w,screen.x+screen.width)-left,
                Math.min(y+h,screen.y+screen.height)-top];
        }
        const row={tag,frame:f,region,ms:clock(),windows:matches().map(w=>[title(w),frame(w)])};
        await shot('action-'+tag,region);
        row.end=clock();
        if(probe)row.atspi=await accessible();
        log.rows.push(row);
        store();
        return row.atspi?.rows??[];
    };
    const key=async (code,...mods)=>{
        event('key',{code,mods});
        for(const mod of mods)io.notify(mod,true);
        try {await io.key(code);}
        finally {for(const mod of mods.reverse())io.notify(mod,false);}
    };
    const dismiss=async()=>{
        await key(K.KEY_Escape);
        await pause(180);
    };
    const center=(x,y)=>{
        const [l,t,w,h]=frame(win);
        return [Math.round(l+(x<0?w+x:x)),Math.round(t+(y<0?h+y:y))];
    };
    const click=async (x,y,n=1)=>{
        const at=center(x,y);
        event('click',{at,n});
        await io.click(at,n);
    };
    const body=async()=>io.move(...center(322,190),120);
    const activate=async()=>{
        win.activate(global.get_current_time());
        await until(()=>win.has_focus() && main(),'main browser focus after dialog');
        await pause(245);
    };
    const selected=a=>a.find(o=>o.role==='page tab' && o.flags.includes('selected'));
    const tabs=a=>a.filter(o=>o.role==='page tab' && o.box && o.box[2]>20);
    const menuItem=(a,pattern)=>a.find(o=>pattern.test(o.name));
    const popup=async (tag,shortcut,pattern)=>{
        await key(shortcut,ctrl,shift);
        const other=await waitFor(()=>matches().find(w=>w!==win && pattern.test(title(w))),4000);
        await snap(tag,{whole:true,delay:630});
        result(tag+' window',!!other,other?title(other):matches().map(title));
        if(other) {
            other.activate(global.get_current_time());
            await pause(210);
            if(tag==='private'){
                // Record both explicit pointer states. On entry the panel
                // pointer can still sit over the browser's application menu.
                const [x,y,width]=frame(other);
                await io.move(x+width-(nova?18:24),y+(nova?54:64),460);
                await snap('private-menu-hover',{whole:true,delay:110});
                await io.move(x+322,y+243,550);
                await snap('private-rest',{whole:true,delay:350});
            }
            await key(K.KEY_w,ctrl);
            const closed=await waitFor(()=>!matches().includes(other));
            result(tag+' dismissed',!!closed,tag);
        }
        await activate();
    };
    try {
        await activate();
        await body();
        const initial=await snap('initial',{probe:true});
        result('Firefox accessibility tree',!!initial.length,'AT-SPI nodes '+initial.length);
        result('Window title corresponds to test page',page(),title(win));

        // Check keyboard focus, address suggestions, and content scrolling.
        await key(K.KEY_l,ctrl);
        const url=await snap('url',{probe:true});
        const focused=url.find(o=>o.flags.includes('focused'));
        result('Address field keyboard focus',url.length?/entry|text|combo box/.test(focused?.role):null,focused??'no accessibility node');
        await io.text('desktop');
        await pause(420);
        await key(K.KEY_Down);
        const suggestions=await snap('suggestions',{probe:true});
        const selectedResult=suggestions.find(r=>r.role==='list item' && r.flags.includes('selected'));
        result('Keyboard selects offline search suggestion',suggestions.length?!!selectedResult:null,
            selectedResult?.name??'no selected item');
        await dismiss();
        await dismiss();
        await click(340,198);
        for(let n=0;n<5;n++){
            io.pointer.notify_discrete_scroll(now(),K.ScrollDirection.DOWN,K.ScrollSource.WHEEL);
            await pause(36);
        }
        await snap('scroll',{delay:420});
        await key(K.KEY_Home,ctrl);
        await snap('page-top');
        await click(368,228,3);
        const context=await snap('context',{probe:true});
        result('Context menu items',context.length?!!menuItem(context,/save page as/i):null,'Save Page As');
        await dismiss();

        // A popup, a keyboard-opened panel, a separate library window and
        // the add-on manager tab use different browser surfaces.
        await click(nova?-18:-24,nova?54:64);
        await key(K.KEY_Down);
        const menu=await snap('menu',{probe:true});
        const addOnShortcut=menuItem(menu,/extensions and themes/i);
        result('Application menu',menu.length?!!menuItem(menu,/new private window/i):null,addOnShortcut?.name);
        await dismiss();
        await key(K.KEY_d,ctrl);
        await snap('bookmark',{probe:true});
        await key(K.KEY_Return);
        await pause(340);
        await key(K.KEY_b,ctrl);
        const sidebar=await snap('sidebar',{probe:true,delay:580});
        result('Bookmarked from Ctrl+D',sidebar.length?!!menuItem(sidebar,/edit this bookmark/i):null,'Edit this bookmark');
        result('Bookmarks sidebar has search',sidebar.length?!!menuItem(sidebar,/search bookmarks/i):null,'Search bookmarks');
        await key(K.KEY_b,ctrl);
        await pause(440);
        await popup('downloads',K.KEY_y,/library|download/i);
        // The Nova keyboard shortcut is Ctrl+Shift+F. ESR still uses A.
        await key(addOnShortcut?.name.endsWith('Shift+F') || nova?K.KEY_f:K.KEY_a,ctrl,shift);
        const addons=await waitFor(()=>/add-ons|extensions|addons/i.test(title(win)),6800);
        await snap('extensions',{delay:750});
        result('Add-ons manager in tab',!!addons,title(win));
        if(!page())await key(K.KEY_w,ctrl);
        await until(page,'returned from extension manager');
        await popup('private',K.KEY_p,/private/i);
        await body();

        // Use independent evidence for a pin: after the operation the
        // context menu must offer Unpin and no longer offer Pin.
        const tabX=175,tabY=nova?18:22;
        await click(tabX,tabY,3);
        const beforePin=await snap('tab-menu',{probe:true});
        await key(K.KEY_p);
        await body();
        const pinned=await snap('pin',{probe:true});
        await click(nova?60:103,tabY,3);
        const unpin=await snap('pin-menu',{probe:true});
        const pinCommand=menuItem(beforePin,/^Pin( Tab)?$/i);
        const unpinCommand=menuItem(unpin,/^Unpin( Tab)?$/i);
        const pinBySize=selected(pinned)?.box?.[2] < selected(initial)?.box?.[2];
        result('Pin context becomes Unpin',initial.length?!!(pinCommand&&unpinCommand)||pinBySize:null,
            [pinCommand?.name,unpinCommand?.name,selected(initial)?.box,selected(pinned)?.box]);
        await key(K.KEY_p);
        await body();
        const normal=await snap('unpin',{probe:true});
        result('Original tab width after unpin',selected(normal)?.box&&selected(initial)?.box?
            Math.abs(selected(normal).box[2]-selected(initial).box[2])<3:null,
            [selected(normal)?.box,selected(initial)?.box]);

        await key(K.KEY_t,ctrl);
        const created=await waitFor(()=>!page());
        const newTab=await snap('new-tab',{probe:true,delay:590});
        result('New tab selected',!!created,title(win));
        await key(K.KEY_Page_Up,ctrl);
        result('Switch to original tab',!!await waitFor(page),title(win));
        await key(K.KEY_Page_Down,ctrl);
        result('Switch to new tab',!!await waitFor(()=>!page()),title(win));
        await key(K.KEY_Page_Up,ctrl,shift);
        const moved=await snap('move-tab',{probe:true,delay:460});
        result('Keyboard reorders tab',selected(newTab)?.box && selected(moved)?.box?
            selected(moved).box[0]<selected(newTab).box[0]:null,[selected(newTab)?.box,selected(moved)?.box]);
        await key(K.KEY_Page_Down,ctrl,shift);
        await pause(410);
        await click(394,tabY,3);
        await snap('group-menu',{probe:true});
        await key(K.KEY_g);
        await pause(350);
        await snap('group-editor',{probe:true});
        await io.text('dew');
        await key(K.KEY_Return);
        await body();
        const group=await snap('group',{probe:true,delay:510});
        result('Group rendered',group.length?!!menuItem(group,/^dew\b/i):null,
            group.filter(o=>/dew/i.test(o.name)));
        await dismiss();
        if(!page())await key(K.KEY_w,ctrl);
        result('Close new tab and return',!!await waitFor(page),title(win));
        await pause(440);
        await key(K.KEY_t,ctrl);
        await pause(480);
        for(let n=0;n<8;n++)
            await key(n%2?K.KEY_Page_Down:K.KEY_Page_Up,ctrl);
        result('Repeated switching returns to second tab',!!await waitFor(()=>!page()),title(win));
        if(!page())await key(K.KEY_w,ctrl);
        await until(page,'original page after rapid tabs');
        await snap('rapid');

        // Browser AT-SPI positions include its decoration shadow. Locate
        // the native menu entry at runtime. Its label has no accesskey and
        // typing "t" may dispatch New Tab instead of Turn on Vertical Tabs.
        const dx=initial.find(o=>o.role==='document web' && o.box)?.box[0] ??
            Math.max(...initial.filter(o=>o.role==='button' && o.name==='Close' && o.box)
                .map(o=>o.box[0]+o.box[2]-expected[2]),0);
        const dy=selected(initial)?.box?.[1]??0;
        const pick=async (nodes,pattern)=>{
            const box=menuItem(nodes,pattern)?.box;
            if(!box) {await dismiss();return;}
            const [x,y,w,h]=box;
            await click(x+w/2-dx,y+h/2-dy);
            await pause(550);
        };
        await click(708,tabY,3);
        const toolbar=await snap('toolbar-menu',{probe:true});
        await pick(toolbar,/turn on vertical/i);
        await dismiss();
        await body();
        const vertical=await snap('vertical',{probe:true});
        const firstTab=tabs(vertical)[0];
        result('Vertical tabs through toolbar menu',firstTab?.box?
            firstTab.box[1]>42 && firstTab.box[0]<110:null,
            [menuItem(toolbar,/turn on vertical/i)?.name,firstTab?.box]);
        await click(155,21,3);
        const toggleOff=await snap('vertical-menu',{probe:true});
        await pick(toggleOff,/turn off vertical/i);
        await dismiss();
        await body();
        const horizontal=await snap('horizontal',{probe:true});
        result('Back to horizontal tabs',tabs(horizontal)[0]?.box?
            tabs(horizontal)[0].box[1]<42:null,tabs(horizontal)[0]?.box??null);

        // Native pointer operations use the coordinates of this Firefox
        // build, in the isolated display only. The local second page marks
        // actual reload navigation in its own title.
        const btn=async name=>{
            // ESR retains a sidebar toggle after switching the tab layout.
            // The original Back/Forward/Reload boxes can now be shifted.
            // Reload is temporarily replaced or disabled during navigation.
            let node;
            for(let attempt=0;attempt<8;attempt++) {
                const {rows,error}=await accessible();
                const controls=rows.filter(n=>n.role==='button'&&n.box&&n.box[1]<100);
                node=controls.find(n=>n.name===name && n.flags.includes('enabled'));
                event('toolbar target',{name,attempt,box:node?.box,error,
                    visible:node?undefined:controls.map(b=>[b.name,b.flags])});
                if(node)break;
                await pause(200);
            }
            if(!node)throw Error('No native toolbar target '+name);
            const [x,y,w,h]=node.box;
            await click(x+w/2-dx,y+h/2-dy);
        };
        const clipboard=St.Clipboard.get_default(),which=St.ClipboardType.CLIPBOARD;
        try {
            clipboard.set_text(which,'file:///tmp/iseul/second.html');
            await key(K.KEY_l,ctrl);
            await key(K.KEY_v,ctrl);
            await key(K.KEY_Return);
            await until(()=>/Blue Hour.*#\d+/.test(title(win)),'second local document');
        }finally{clipboard.set_text(which,'');}
        await snap('second-local');
        const stamp=()=>title(win).match(/Blue Hour.*#([0-9.]+)/)?.[1];
        const beforeReload=stamp();
        await btn('Reload');
        result('Toolbar reload',!!await waitFor(()=>Number(stamp())>Number(beforeReload)),
            {before:beforeReload,after:stamp()});
        await snap('reload');
        await btn('Back');
        result('Toolbar back',!!await waitFor(()=>title(win).includes('파도와 빛')),title(win));
        await snap('back');
        await btn('Forward');
        result('Toolbar forward',!!await waitFor(()=>title(win).includes('Blue Hour')),title(win));
        await snap('forward');
        await btn('Back');
        await until(()=>title(win).includes('파도와 빛'),'original document after history');
        await body();
        await key(K.KEY_t,ctrl);
        const dragStart=await snap('drag-start',{probe:true,delay:580});
        const target=selected(dragStart)?.box,first=tabs(dragStart).find(o=>o.name.includes('파도와 빛'))?.box;
        if(target&&first&&target[0]>first[0]) {
            const from=target[0]+70-dx,to=first[0]+20-dx;
            await io.move(...center(from,tabY),180);
            event('drag tab',{from,to,tabY,wall:GLib.get_real_time()/1000});
            io.button(true);
            try {
                for(let n=1;n<=21;n++)await io.move(...center(from+(to-from)*n/21,tabY),16);
            }finally{io.button(false);}
            event('drop tab',{wall:GLib.get_real_time()/1000});
            await body();
            const dragEnd=await snap('drag-end',{probe:true,delay:610});
            const final=selected(dragEnd)?.box;
            // Sidebar tools also expose the page-tab role. Verify the
            // two actual tab identities exchanged x positions on this row.
            const other=tabs(dragEnd).find(o=>o.name.includes('파도와 빛'))?.box;
            result('Pointer reorders tab',final&&other?
                Math.abs(final[0]-first[0])<3 && Math.abs(other[0]-target[0])<3 &&
                final[1]===first[1] && other[1]===target[1] && target[0]-first[0]>100:null,
                {target,first,final,other});
        }else result('Pointer reorders tab',null,'Missing tab positions');
        if(!page())await key(K.KEY_w,ctrl);
        await until(()=>title(win).includes('파도와 빛'),'original after tab drag');
        await pause(490);
        if(ctx.stock && GLib.getenv('DWN_NAMES')){
            check(log.results.find(r=>r.tag==='Pointer reorders tab')?.ok===true &&
                !log.results.some(r=>r.ok===false),'native pointer drag control complete');
            return;
        }
        await key(K.KEY_F11);
        result('Fullscreen on',!!await waitFor(()=>win.is_fullscreen()),frame(win));
        await snap('fullscreen',{delay:970});
        const exiting=clock();
        await key(K.KEY_F11);
        const exited=!!await waitFor(()=>!win.is_fullscreen(),ctx.stock?12000:3300);
        result('Fullscreen off',exited,frame(win));
        event('fullscreen exit',{elapsed:clock()-exiting,actual:frame(win)});
        if(!exited)throw Error('No verified window surface after F11');
        await pause(620);

        const [x,y,w,h]=frame(win);
        const at=center(698,22);
        await io.move(...at,180);
        event('window drag',{at});
        io.button(true);
        try {
            for(let i=1;i<=15;i++)await io.move(at[0]+4*i,at[1]+2*i,18);
        } finally {io.button(false);}
        await snap('dragged');
        const [nx,ny]=frame(win);
        result('Dragged titlebar',Math.abs(nx-x)>15 && Math.abs(ny-y)>8,
            {from:[x,y],to:[nx,ny]});
        win.move_resize_frame(true,x,y,w-106,h-70);
        result('Resize shrink',!!await waitFor(()=>frame(win)[2]<w-70 && frame(win)[3]<h-30),frame(win));
        await snap('resized');
        win.move_resize_frame(true,...expected);
        await waitFor(()=>sameSize(frame(win),expected));
        await body();
        await snap('controls',{delay:690});

        // A Wayland pointer event is converted to surface coordinates at
        // motion time. A stationary pointer can retain the old coordinates
        // if the window was still scaling during the unminimize animation.
        const settled=async tag=>{
            let last=null,stable=0;
            await until(()=>{
                const actor=global.get_window_actors().find(a=>a.get_meta_window()===win);
                if(!actor?.mapped || win.minimized || !win.has_focus() ||
                    actor.scale_x!==1 || actor.scale_y!==1 ||
                    ['x','y','scale-x','scale-y'].some(p=>actor.get_transition(p))){
                    stable=0;
                    return false;
                }
                const box=ctx.rect(actor);
                stable=last?.every((v,i)=>v===box[i]) ? stable+1 : 0;
                last=box;
                return stable>=3;
            },'stable focused Firefox surface before '+tag);
            event('settled '+tag,{frame:frame(win),actor:last});
        };
        const press=async (tag,dx,condition)=>{
            await settled(tag);
            await body();
            const pos=center(-dx,tabY);
            event('hover '+tag,{pos});
            await io.move(...pos,335);
            await snap(tag+'-hover',{delay:0});
            // Keep the immediate frame as evidence. Capture a second
            // stationary point after the native scroll indicator has faded.
            if(tag==='maximize')await snap('maximize-rest',{delay:1730});
            if(!main() || !win.has_focus())
                throw Error('Firefox lost pointer target before '+tag);
            io.button(true);
            try {await snap(tag+'-pressed',{delay:190});}
            finally {event('release '+tag);io.button(false);}
            const ok=!!await waitFor(condition,5400);
            result(tag+' via pointer',ok,pos);
            await pause(650);
            return ok;
        };
        if(await press('minimize',96,()=>win.minimized)) {
            await snap('minimized',{whole:true});
            win.unminimize();await activate();
        }
        const maximized=()=>frame(win)[2]>=screen.width-4;
        if(await press('maximize',59,maximized)) {
            await snap('maximized');
            await press('restore',59,()=>sameSize(frame(win),expected));
        }
        await snap('restored');
        await press('close',22,()=>!main());
    } finally {
        io.close();
        store();
    }
    const failures=log.results.filter(r=>r.ok===false).map(r=>r.tag);
    check(!failures.length,'browser action assertions '+failures.join(', '));
}
