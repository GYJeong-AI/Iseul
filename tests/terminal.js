import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {launch} from './studio.js';
import {devices,normal} from './devices.js';
import {record} from './recording.js';
import {showLevel} from './osd_scene.js';

const source=Gio.SettingsSchemaSource.get_default();
const store=(schema,path=null)=>Gio.Settings.new_full(source.lookup(schema,true),null,path);
const id='11111111-1111-4411-a111-111111111111';
const next='22222222-2222-4222-b222-222222222222';
const read=path=>new TextDecoder().decode(GLib.file_get_contents(path)[1]);
const exists=path=>GLib.file_test(path,GLib.FileTest.EXISTS);

export async function exercise(ctx) {
    const {ext,dir,uuid,check,s,until,pause,shot,save,rect}=ctx;
    if(!GLib.get_user_config_dir().startsWith(dir+'/')) throw new Error('Isolated lab only');
    const wm=store('org.gnome.desktop.wm.preferences');
    wm.set_string('button-layout','appmenu:minimize,maximize,close');
    const gtk=GLib.get_user_config_dir()+'/gtk-4.0/';
    const css=gtk+'gtk.css';
    const original='/* personal GTK style */\nwindow.no-match {opacity:.9;}\n';
    GLib.mkdir_with_parents(gtk,448);
    GLib.file_set_contents(css,original);
    const g=store('org.gnome.Terminal.ProfilesList');
    const gapp=store('org.gnome.Terminal.Legacy.Settings');
    g.set_strv('list',[id,next]);
    g.set_string('default',id);
    const profile=ident=>store('org.gnome.Terminal.Legacy.Profile','/org/gnome/terminal/legacy/profiles:/:'+ident+'/');
    const gp=profile(id);
    const transparent=source.lookup('org.gnome.Terminal.Legacy.Profile',true).has_key('background-transparency-percent');
    gp.set_string('background-color','#516371');
    profile(next).set_string('background-color','#445566');
    gapp.set_string('theme-variant','light');
    const ptyxis=source.lookup('org.gnome.Ptyxis',true)&&exists('/usr/bin/ptyxis');
    const p=ptyxis?store('org.gnome.Ptyxis'):null;
    const pp=ptyxis?store('org.gnome.Ptyxis.Profile','/org/gnome/Ptyxis/Profiles/'+id+'/'):null;
    if(p) {
        p.set_strv('profile-uuids',[id]);
        p.set_string('default-profile-uuid',id);
        p.set_string('interface-style','light');
        pp.set_double('opacity',.85);
        pp.set_string('palette','gnome');
    }
    const styled=()=>read(css).includes('Desktop Widgets Next: Ptyxis');
    const bin=dir+'/terminal-bin';
    GLib.mkdir_with_parents(bin,448);
    // No systemd user manager exists on this private bus. Use the agent's
    // native spawn implementation via PATH without systemd-run.
    for(const name of ['which','env','sh','bash'])
        if(exists('/usr/bin/'+name)) Gio.File.new_for_path(bin+'/'+name).make_symbolic_link('/usr/bin/'+name,null);
    const palette=GLib.get_user_data_dir()+'/org.gnome.Ptyxis/palettes/Desktop Widgets Next Compact.palette';
    const root=GLib.get_user_data_dir()+'/gnome-shell/extensions/'+uuid;
    const startIntegration=async()=>{
        s.set_boolean('terminal-theme-enabled',true);
        s.set_string('terminal-style','classic');
        s.set_int('terminal-transparency',30);
        s.set_int('terminal-header-transparency',43);
        await pause(250);
        check(!ext.terminal&&gp.get_string('background-color')==='#516371'&&read(css)===original,'no changes without opt-in');
        s.set_boolean('terminal-integration',true);
        await until(()=>ext.terminal?.ready,'claimed supported profiles');
        check(gp.get_string('background-color')==='#18202f','GNOME dark background');
        check(gapp.get_string('theme-variant')==='dark','GNOME dark variant');
        if(transparent)check(gp.get_int('background-transparency-percent')===30,'GNOME transparency 30%');
        if(p) {
            check(Math.abs(pp.get_double('opacity')-.7)<.0001,'Ptyxis opacity 70%');
            check(p.get_string('interface-style')==='dark','Ptyxis dark variant');
            check(read(css).endsWith(original)&&styled()&&exists(palette),'namespaced Ptyxis CSS and palette');
        }
    };
    if(!ctx.stock)await startIntegration();
    const controls=ctx.scenario==='terminal_buttons';
    const command=dir+'/sample.sh';
    GLib.file_set_contents(command,"printf '  ~  $ ls\\n  Desktop    Documents    Music\\n\\n  01   Modern terminals    2026\\n  02   GTK · Wayland  ✓\\n'; /usr/bin/sleep "+(controls?24:GLib.getenv('DWN_DETAIL')?13:8));
    const records=[];
    const open=async(app,style,mode='fixture')=>{
        const before=new Set(global.get_window_actors());
        const env=app==='ptyxis'?['/usr/bin/env','PATH='+bin,'SHELL=/bin/sh']:[];
        const cmd=mode==='stock'?['/usr/bin/ptyxis','--new-window']:
            ['/usr/bin/python3','-B',root+'/platform/terminal/start.py',app,...(mode==='fixture'?['/bin/sh',command]:[])];
        const child=launch(ctx,[...env,...cmd],app+'-'+style+'.log');
        let failed=false;
        child.wait_async(null,(proc,res)=>{proc.wait_finish(res);failed=!proc.get_successful();});
        const win=await until(()=>failed||global.get_window_actors().find(a=>!before.has(a)&&a.mapped&&
            !a.get_meta_window().is_skip_taskbar()),app+' startup',8000);
        check(!failed,'launch '+app+' '+style);
        await pause(860);
        const meta=win.get_meta_window();
        const frame=meta.get_frame_rect();
        records.push({app,style,wm:meta.get_wm_class(),rect:rect(win),frame:[frame.x,frame.y,frame.width,frame.height]});
        save('terminals',records);
        await shot(app+'-'+style);
        check(meta.get_wm_class()?.toLowerCase().includes(app==='ptyxis'?'ptyxis':'terminal'),'mapped '+app);
        return win;
    };
    if(ctx.scenario==='terminal_refresh'){
        check(!!p,'Ptyxis available');
        p.set_boolean('prompt-on-close',false);
        const io=devices(ctx);
        const close=async actor=>{
            actor.get_meta_window().delete(global.display.get_current_time_roundtrip?.() || (Math.floor(GLib.get_monotonic_time()/1000)>>>0) || 1);
            await until(()=>!global.get_window_actors().includes(actor),'only private fixture closed',4800);
        };
        try {
            await io.move(543,514,200);
            await normal(ctx);
            const first=await open('ptyxis','previous','stock');
            if(ctx.stock) {
                check(!styled() && read(css)===original,'Ptyxis with no Next stylesheet');
                await close(first);
                await pause(500);
                return;
            }
            const pid=actor=>actor.get_meta_window().get_pid();
            s.set_string('terminal-style','liquid');
            s.set_int('terminal-header-transparency',25);
            await until(()=>read(css).includes('linear-gradient'),'updated scoped CSS');
            await pause(470);
            await shot('ptyxis-existing');
            const second=await open('ptyxis','fresh','studio');
            const separate=pid(first)!==pid(second);
            save('open-style',{separate});
            if(!ctx.reference)check(separate,'new style in a fresh GTK process');
            check(global.get_window_actors().includes(first),'original session still present');
            await close(second);
            await pause(400);
            await shot('ptyxis-undisturbed');
            check(global.get_window_actors().includes(first),'other terminal not closed');
            await close(first);
        } finally {
            io.close();
            if(!ctx.stock)s.set_boolean('terminal-integration',false);
        }
        await until(()=>s.get_string('ptyxis-theme-backup')==='{}','Ptyxis profile released');
        check(read(css)===original,'previous CSS restored');
        return;
    }
    if(controls) {
        const detailed=!!GLib.getenv('DWN_DETAIL');
        if(detailed){
            wm.set_string('button-layout',':minimize,maximize,close');
            s.set_int('terminal-transparency',3);
            s.set_int('terminal-header-transparency',25);
        }
        gapp.set_boolean('confirm-close',false);
        if(p) p.set_boolean('prompt-on-close',false);
        const io=devices(ctx);
        try {
            await io.move(550,610,135);
            await io.move(570,615,350);
            await normal(ctx);
            const interact=async mark=>{
                for(const app of ['gnome-terminal',...(p?['ptyxis']:[])]) {
                    for(const style of ['classic','liquid']) {
                        s.set_string('terminal-style',style);
                        await pause(360);
                        const win=await open(app,style),meta=win.get_meta_window();
                        const rect=()=>meta.get_frame_rect();
                        const initial=rect();
                        const offsets=app==='ptyxis'?[27,54,82]:[25,58,93];
                        const act=async i=>{
                            const {x,y,width}=rect();
                            const where=[x+width-offsets[i],y+23];
                            if(detailed&&(style==='liquid'||ctx.observe)){
                                const label=tag+'-'+['close','maximize','minimize'][i]+(width>initial.width+100?'-full':'');
                                const actor=()=>global.get_window_actors().includes(win)?win:null;
                                mark(label+'-enter',{where});
                                ctx.observe?.(label+'-enter',actor);
                                await io.move(...where,263);
                                await shot(label+'-hover');
                                mark(label+'-press');
                                ctx.observe?.(label+'-press',actor);
                                io.button(true);
                                await pause(255);
                                await shot(label+'-down');
                                mark(label+'-release');
                                ctx.observe?.(label+'-release',actor);
                                io.button(false);
                                await pause(130);
                            } else await io.click(where);
                            await pause(490);
                            ctx.observe?.();
                        };
                        const tag=app+'-'+style;
                        await act(1);
                        await shot(tag+'-max');
                        check(rect().width>initial.width+100,'maximize '+tag);
                        await act(1);
                        check(Math.abs(rect().width-initial.width)<5,'restore '+tag);
                        await act(2);
                        check(meta.minimized,'minimize '+tag);
                        ctx.observe?.(tag+'-unminimize',()=>win);
                        meta.unminimize();
                        meta.activate(global.get_current_time());
                        await pause(520);
                        ctx.observe?.();
                        check(!meta.minimized,'unminimize '+tag);
                        await act(0);
                        await until(()=>!global.get_window_actors().includes(win),'close '+tag,3800);
                        check(true,'close '+tag);
                        await io.move(450,345);
                    }
                }
            };
            if(GLib.getenv('DWN_CAPTURE'))await record(ctx,interact);
            else await interact(()=>{});
        } finally {
            io.close();
            s.set_boolean('terminal-integration',false);
        }
        await until(()=>s.get_string('terminal-theme-backup')==='{}','profiles cleaned up');
        return;
    }
    const gn=await open('gnome-terminal','classic');
    const pt=p?await open('ptyxis','classic'):null;
    s.set_string('terminal-style','liquid');
    s.set_int('terminal-transparency',45);
    s.set_int('terminal-header-transparency',58);
    await until(()=>gp.get_string('background-color')==='#192330','updated GNOME palette');
    await pause(400);
    if(p)check(read(css).includes('linear-gradient')&&read(palette).includes('#192330'),'Ptyxis liquid');
    const focus=win=>win.get_meta_window().activate(global.get_current_time());
    if(pt){focus(pt);await pause(270);await shot('ptyxis-resync');}
    focus(gn);
    await pause(400);
    await shot('gnome-terminal-liquid');
    if(GLib.getenv('DWN_DETAIL')) {
        const osd=Main.osdWindowManager._osdWindows[Main.layoutManager.primaryIndex];
        const lens=()=>ext.panel.polish.cards.get(osd._hbox)?.surface;
        const out=Main.layoutManager.primaryMonitor;
        s.set_string('theme-style','liquid');
        for(const [name,actor] of [['terminal',gn],['ptyxis',pt]]) {
            if(!actor)continue;
            focus(actor);
            await pause(280);
            const [x,y,w,h]=rect(actor);
            actor.translation_x=Math.round(out.x+(out.width-w)/2-x);
            actor.translation_y=Math.round(out.y+out.height-h-y);
            showLevel(osd,.48);
            await pause(430);
            if(!ctx.reference)
                check(!!lens().view?.sources.has(actor),'OSD samples '+name);
            await shot(name+'-osd');
            osd.cancel();
            await until(()=>!osd.mapped&&!lens().view,'clean '+name);
            actor.set_translation(0,0,0);
        }
        focus(gn);
    }
    s.set_string('app-color-mode','dark');
    s.set_string('theme-style','classic');
    s.set_string('theme-color-mode','dark');
    await pause(380);
    check(gp.get_string('background-color')==='#192330','material independent of desktop and app');
    if(p)check(Math.abs(pp.get_double('opacity')-.55)<.0001,'Ptyxis opacity 55%');
    g.set_string('default',next);
    await until(()=>profile(next).get_string('background-color')==='#192330','second profile themed');
    check(gp.get_string('background-color')==='#516371','previous profile restored');
    profile(next).set_string('background-color','#559977');
    if(p) {
        pp.set_double('opacity',.62);
        GLib.file_set_contents(css,read(css)+'/* later change */\n');
    }
    s.set_boolean('terminal-integration',false);
    await until(()=>!ext.terminal&&s.get_string('terminal-theme-backup')==='{}'&&s.get_string('ptyxis-theme-backup')==='{}','recover');
    check(profile(next).get_string('background-color')==='#559977','GNOME external profile edit kept');
    check(gapp.get_string('theme-variant')==='light','GNOME variant restored');
    if(transparent) check(gp.get_user_value('background-transparency-percent')===null,'unset restored');
    if(p) {
        check(Math.abs(pp.get_double('opacity')-.62)<.0001&&pp.get_string('palette')==='gnome','Ptyxis external setting kept');
        check(read(css)===original+'/* later change */\n','GTK file content retained');
        check(!styled()&&!exists(palette),'authored assets removed');
    }
    await pause(450);
    await shot('gnome-terminal-restored');
    await until(()=>![gn,pt].some(w=>w&&global.get_window_actors().includes(w)),'fixture windows close naturally',14000);
    for(let i=0;i<4;i++) {
        s.set_boolean('terminal-integration',true);
        await pause(85);
        s.set_boolean('terminal-integration',false);
        await pause(75);
    }
    s.set_boolean('terminal-integration',true);
    await until(()=>ext.terminal?.ready,'repeated toggles recovered',7000);
    if(p)await open('ptyxis','liquid');
    Main.extensionManager.disableExtension(uuid);
    await until(()=>s.get_string('terminal-theme-backup')==='{}'&&s.get_string('ptyxis-theme-backup')==='{}','stop after extension disabled');
    check(profile(next).get_string('background-color')==='#559977','rapid toggles preserve last user value');
    if(p)check(read(css)===original+'/* later change */\n'&&!styled(),'rapid toggles preserve CSS');
    if(p)await until(()=>!global.get_window_actors().some(a=>a.get_meta_window().get_wm_class()?.toLowerCase().includes('ptyxis')),'terminal process closed',12000);
    s.set_boolean('terminal-integration',false);
    await ctx.enable();
    await pause(380);
}
