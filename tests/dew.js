// One isolated compositor, profile, visual fixture and browser per run.
// The non-recorded benchmark never requests a screenshot during a sample.
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GObject from 'gi://GObject';
import Clutter from 'gi://Clutter';
import {esrGuest} from './esr.js';
import {change} from './firefox_theme.js';
import {devices,normal,now} from './devices.js';
import {refresh} from './refresh.js';
import {launch} from './studio.js';

const bms='blur-my-shell@aunetx';
const plan=GLib.getenv('DWN_DEW_PLAN'),variant=GLib.getenv('DWN_DEW_GROUP');
const run=Number(GLib.getenv('DWN_DEW_RUN'));
const acting=plan==='actions';
const live=()=>global.get_window_actors().filter(a=>a.mapped &&
    /firefox/i.test(a.get_meta_window().get_wm_class()??'') && a.width>550 && a.height>350);
const ctrl=Clutter.KEY_Control_L;
function blur(){
    const source=Gio.SettingsSchemaSource.new_from_directory(
        GLib.get_user_data_dir()+'/gnome-shell/extensions/'+bms+'/schemas',
        Gio.SettingsSchemaSource.get_default(),false);
    const group=sub=>new Gio.Settings({settings_schema:source.lookup('org.gnome.shell.extensions.blur-my-shell.'+sub,false)});
    for(const p of ['overview','appfolder','panel','dash-to-dock','screenshot','lockscreen','window-list','popup'])
        group(p).set_boolean('blur',false);
    const app=group('applications');
    for(const [k,v] of Object.entries({'static-blur':true,'enable-all':true,'dynamic-opacity':false,blur:true}))
        app.set_boolean(k,v);
    app.set_int('opacity',255);
    return app;
}

export async function exercise(ctx) {
    const {dir,check,until,save,pause,shot,rect}=ctx;
    const args=esrGuest(ctx);
    const render=JSON.parse(GLib.getenv('DWN_BROWSER_GL_ARGS')||'[]');
    if(plan==='probe'&&render.length)
        render.push('--setenv','MOZ_GFX_DEBUG','1');
    const fullGuest=acting&&!args.length&&!render.length&&GLib.getenv('DWN_GUEST_ACTIONS')==='1'&&
        GLib.getenv('DWN_SOURCE')==='/tmp/dwn-source'&&
        GLib.file_test('/tmp/iseul/page.html',GLib.FileTest.IS_REGULAR);
    check((args.includes('/tmp/iseul/page.html')||fullGuest) && GLib.getenv('DWN_BLUR')==='1',
        'private browser mounts');
    const snap=GLib.getenv('DWN_FIREFOX_BIN')==='/tmp/dwn-firefox/firefox';
    if(snap)check((args.includes('/tmp/dwn-firefox')||fullGuest&&
        GLib.file_test('/tmp/dwn-firefox/firefox',GLib.FileTest.IS_EXECUTABLE)),'isolated Firefox binary');
    const binary=snap?'/tmp/dwn-firefox/firefox':'/usr/bin/firefox-esr';
    check(!GLib.getenv('DWN_CAPTURE') || plan==='video','separate recording run');
    if(plan==='paint'||plan==='primed'){
        for(const [key,value] of Object.entries({
            MOZ_PROFILER_STARTUP:'1',
            MOZ_PROFILER_STARTUP_FEATURES:'nostacksampling,markersallthreads',
            MOZ_PROFILER_STARTUP_FILTERS:'GeckoMain,Renderer,Compositor,RenderBackend,SceneBuilder',
            MOZ_PROFILER_STARTUP_ENTRIES:'2097152',
            MOZ_PROFILER_SHUTDOWN:ctx.dest+'gecko.json',
        }))render.push('--setenv',key,value);
    }
    if(plan==='memory'){
        check(args.includes('/tmp/iseul/dew_memory.py')&&binary==='/tmp/dwn-firefox/firefox',
            'memory wrapper mounted in isolated namespace');
        render.push('/usr/bin/python3','-I','-B','/tmp/iseul/dew_memory.py');
    }
    const io=devices(ctx);
    const pauses=plan==='pauses';
    if(ctx.stock){
        check((pauses||variant==='stock'&&acting)&&GLib.getenv('DWN_PRIVATE_DAEMON')==='1',
            'compositor control confined to disposable browser');
        if(GLib.getenv('DWN_DETAIL'))render.push('--setenv','WAYLAND_DEBUG','client');
        await pause(2750);
    }
    await normal(ctx);
    await io.move(645,437,300);
    await io.move(303,686,350);
    await normal(ctx);
    const bare=pauses?GLib.getenv('DWN_DEW_SKIP_BMS')==='1':!!ctx.stock;
    if(bare)check(pauses||acting&&variant==='stock','isolated desktop control only');
    const app=bare?null:blur();
    if(bare)check(Main.extensionManager.lookup(bms)?.state!==1,'control without Blur my Shell');
    else {
        Main.extensionManager.enableExtension(bms);
        await until(()=>Main.extensionManager.lookup(bms)?.state===1,'Blur my Shell active');
    }
    if(plan==='backdrop'){
        app.set_strv('whitelist',['firefox','firefox_firefox','firefox-esr']);
        app.set_boolean('enable-all',false);
    }
    const hz=await refresh(ctx);
    const log=Gio.File.new_for_path(ctx.dest+'dew-events.jsonl').create(Gio.FileCreateFlags.PRIVATE,null);
    const event=data=>log.write_all(new TextEncoder().encode(JSON.stringify({t:now(),variant,run,...data})+'\n'),null);
    const phase=name=>event({phase:name});
    const results={plan,variant,run,binary,hz,renderNode:render.find(p=>p.startsWith('/dev/dri/'))??null,starts:[]};
    const persist=()=>save('dew',results);
    let child,win,stopped=true,actor;
    async function startBrowser(tag){
        await normal(ctx);
        const start=now();
        const windows=global.display.connect('window-created',(_d,w)=>{
            if(!/firefox/i.test(w.get_wm_class()??''))return;
            if(!sample.created)sample.created=(now()-start)/1000;
        });
        const sample={tag};
        let paint=0;
        try{
            paint=global.stage.connect('after-paint',()=>{
                const a=live()[0];
                if(a && sample.mapped===undefined)sample.mapped=(now()-start)/1000;
                if(a?.get_meta_window()?.get_title()?.includes('Desktop Widgets') && sample.title===undefined)
                    sample.title=(now()-start)/1000;
            });
            const gcProbe=plan==='memory'&&tag==='test'&&GLib.getenv('DWN_TRACE_COLLECTIONS');
            const trace=gcProbe?['--setenv','DWN_COLLECT_THIS_CHILD','1']:[];
            child=launch(ctx,[...args,...trace,...render,binary,'--no-remote','--profile',dir+'/user/lab-profile',
                '--width','1072','--height','700','file:///tmp/iseul/page.html'],tag+'-browser.log');
            stopped=false;
            event({pid:Number(child.get_identifier())});
            child.wait_async(null,(p,r)=>{p.wait_finish(r);stopped=true;});
            actor=await until(()=>stopped||live()[0],'mapped Firefox',14500);
            check(!stopped && GObject.type_name_from_instance(actor)==='MetaWindowActorWayland',tag+' Wayland client');
            win=actor.get_meta_window();
            await until(()=>sample.title!==undefined,'first paint with local page title',17000);
        } catch(error) {
            save('mapped-check',global.get_window_actors().map(a=>[a.get_meta_window().get_wm_class(),a.get_meta_window().get_title(),a.mapped,rect(a)]));
            await shot('failed-window');
            throw error;
        } finally {
            if(paint)global.stage.disconnect(paint);
            global.display.disconnect(windows);
        }
        await pause(650);
        win.move_frame(true,183,91);
        await io.move(87,741,860);
        if(!bare)await until(()=>win.blur_actor?.mapped,'original application blur',12000);
        const f=win.get_frame_rect();
        sample.bounds=[f.x,f.y,f.width,f.height];sample.actor=rect(actor);
        results.starts.push(sample);
        persist();
        if(bare)check(!win.blur_actor,'unmodified control surface');
        else check(app.get_boolean('static-blur')&&app.get_int('opacity')===255,'blur retained '+tag);
        check(f.width===1072&&f.height===700&&f.x===183&&f.y===91,'matched bounds '+tag+' '+sample.bounds);
        return win;
    }
    async function stopBrowser(tag){
        if(!stopped && global.get_window_actors().includes(actor))
            win.delete(global.display.get_current_time_roundtrip?.()||((now()/1000)>>>0)||1);
        const trace=plan==='memory'&&GLib.getenv('DWN_TRACE_COLLECTIONS');
        await until(()=>stopped,'clean exit '+tag,trace?42000:16500);
        check(child.get_successful(),tag+' closed normally');
        await pause(420);
    }
    const helper={...ctx,io,phase,event,hz,results,startBrowser,stopBrowser,pageTitle:'Desktop Widgets',app};
    try{
        if(plan==='probe'&&render.length){
            const inspect=launch(ctx,[...args,...render,'/usr/bin/python3','-B','/tmp/iseul/dew_egl.py'],'egl.log');
            let done=false;
            inspect.wait_async(null,(p,r)=>{p.wait_finish(r);done=true;});
            await until(()=>done,'isolated EGL check',9000);
            check(inspect.get_successful(),'isolated EGL display');
        }
        if(plan==='backdrop'){
            await change(ctx,'glass');
            await (await import('./firefox_backdrop.js')).exercise(helper);
        } else if(plan==='edges') {
            // Use one unchanged profile to measure ordinary variation during
            // restarts and isolate compositor and client contributions.
            await change(ctx,variant==='stock'?'original':'glass');
            const area=[183,91,1072,700];
            for(let n=1;n<=5;n++){
                const tag='repeat-'+n;
                await startBrowser(tag);
                await pause(720);
                await shot(tag+'-glass',area);
                await pause(740);
                await shot(tag+'-static',area);
                app.set_boolean('blur',false);
                await until(()=>!win.blur_actor,'no blur control');
                await pause(780);
                await shot(tag+'-plain',area);
                await stopBrowser(tag);
                app.set_boolean('blur',true);
                await pause(420);
            }
        } else if(plan==='matrix'||plan==='reload'||plan==='custom') {
            if(plan==='custom')await change(ctx,'custom-begin');
            const modes=plan==='custom'?['original','glass','alpha','remove']:plan==='matrix'?['original','opaque','alpha','glass','remove']:
                ['original','glass','test-css','test-svg','test-return','remove'];
            for(const mode of modes) {
                if(plan==='custom' && mode==='alpha')await change(ctx,'custom-edit');
                await change(ctx,mode);
                await startBrowser(mode);
                await pause(720);
                await shot(mode);
                await change(ctx,'busy',mode+'-busy');
                // An enter from outside the toplevel can reach the surface
                // before Firefox receives the next pointer motion. Approach
                // the button from a neutral area inside the title bar.
                await io.move(1055,111,180);
                await io.move(1232,111,100);
                await io.move(1233,110,440);
                check(global.get_pointer().slice(0,2).join(',')==='1233,110' && win.has_focus(),
                    mode+' pointer on active close button');
                await shot(mode+'-hover',[1070,91,185,90]);
                await io.move(87,741,200);
                await io.key(Clutter.KEY_l,ctrl);
                await pause(480);
                await shot(mode+'-focus',[183,91,1072,170]);
                await io.key(Clutter.KEY_Escape);
                await stopBrowser(mode);
            }
        } else {
            await change(ctx,variant==='stock'?'original':'glass');
            const mixed=plan==='memory'&&!!GLib.getenv('DWN_DETAIL');
            const bench=['perf','soak','glide'].includes(plan)||mixed||pauses;
            if(bench){
                phase('warmup');
                await startBrowser('warm');
                await pause(1100);
                await stopBrowser('warm');
                await pause(900);
                phase('startup');
            }
            await startBrowser('test');
            if(!bench)await shot('initial');
            if(acting)await (await import('./dew_actions.js')).exercise(helper,win);
            else if(pauses){
                const enabled=Main.extensionManager.lookup(ctx.uuid)?.state===1;
                check(enabled===!ctx.stock,'expected Iseul extension state');
                results.compositor={iseul:enabled,blur:!bare};
                const {sweep}=await import('./dew_perf.js');
                await pause(10520);
                await sweep(helper,win,actor,9600);
                await pause(550);
                phase('move');
                results.motion=await sweep(helper,win,actor,38400,results.compositor);
                await pause(1000);
            }
            else if(bench&&!mixed)await (await import('./dew_perf.js')).exercise(helper,win,actor,plan);
            else if(plan==='paint'||plan==='primed'||plan==='replay')await (await import('./dew_paint.js')).exercise(helper,win,actor);
            else if(plan==='memory')await (await import('./dew_memory.js')).exercise(helper,win,actor);
            else if(plan==='viewer'){
                for(const name of ['ready','fixes','snap','esr','resources','table','done']){
                    const match=()=>win.get_title()?.includes('viewer '+name);
                    await until(()=>match()||win.get_title()?.includes('viewer ERROR'),'offline report '+name,38500);
                    if(!match())await shot('viewer-error');
                    check(match(),match()?'viewer '+name:win.get_title());
                    if(name==='done')break;
                    await pause(500);
                    await shot('viewer-'+name);
                    await io.key(Clutter.KEY_j);
                }
            }
            else if(plan==='video')await (await import('./dew_video.js')).exercise(helper,win,actor);
            else if(plan==='access'||plan==='reduced'||plan==='probe')await (await import('./dew_access.js')).exercise(helper,win,plan);
            phase('end');
            await stopBrowser('test');
        }
    } finally {
        persist();
        log.close(null);
        if(!stopped)child?.force_exit();
        io.close();
        if(!bare)Main.extensionManager.disableExtension(bms);
    }
}
