import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import Shell from 'gi://Shell';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {launch} from './studio.js';

export async function exercise(ctx) {
    const {s,ext,uuid,record,until,pause,check,shot,save,enable}=ctx;
    const older='desktop-widgets@local';
    const legacy=Main.extensionManager.lookup(older);
    const registry=new Gio.Settings({schema_id:'org.gnome.shell'});
    // Exercise the hidden native dash without the extension, any custom style
    // or a running Iseul process. Its deferred work has a 20 s timeout.
    if (ctx.stock) {
        const id=GLib.getenv('DWN_DETAIL')?'io.github.desktopwidgets.Next.desktop':'org.gnome.Calculator.desktop';
        const app=Shell.AppSystem.get_default().lookup_app(id);
        check(app?.get_id()===id,'control launcher registered');
        const before=registry.get_strv('favorite-apps');
        registry.set_strv('favorite-apps',[id]);
        check(registry.get_strv('favorite-apps')[0]===id,'favorite changed');
        await pause(22300);
        await shot('stock-favorite');
        registry.set_strv('favorite-apps',before);
        await pause(350);
        check(legacy.state!==1,'v41 remained off');
        return;
    }
    const folder=GLib.get_user_data_dir();
    const source=Gio.SettingsSchemaSource.new_from_directory(folder+'/gnome-shell/extensions/'+older+'/schemas',
        Gio.SettingsSchemaSource.get_default(),false);
    const old=Gio.Settings.new_full(source.lookup('org.gnome.shell.extensions.desktop-widgets',false),null,null);
    old.set_boolean('terminal-theme-enabled',false);
    old.set_boolean('topbar-show-codex',false);
    old.set_boolean('topbar-visible',true);
    old.set_boolean('theme-enabled',true);
    old.set_string('theme-style','liquid');
    old.set_boolean('topbar-show-codex',false);
    old.set_string('positions','{}');
    check(legacy&&legacy.state!==1,'v41 retained and inactive');
    const entry=folder+'/applications/io.github.desktopwidgets.Next.desktop';
    const open=async(tag)=>{
        const before=new Set(global.get_window_actors());
        const launcher=launch(ctx,['/usr/bin/gio','launch',entry],tag+'.log');
        await new Promise(resolve=>launcher.wait_async(null,resolve));
        check(launcher.get_successful(),tag+' entry launched');
        const win=await until(()=>global.get_window_actors().find(a=>!before.has(a)&&a.mapped&&
            a.get_meta_window().get_gtk_application_id()==='io.github.desktopwidgets.Next'),tag+' visible',10000);
        await pause(700);
        check(global.display.focus_window===win.get_meta_window(),tag+' active');
        if(tag==='installed' && record.metadata.name==='Iseul'){
            const app=Shell.WindowTracker.get_default().get_window_app(win.get_meta_window());
            const info=Shell.AppSystem.get_default().lookup_app('io.github.desktopwidgets.Next.desktop')?.get_app_info();
            check(info?.get_id()==='io.github.desktopwidgets.Next.desktop','installed desktop app registered');
            const icon=info.get_icon();
            const path=icon.get_file?.().get_path();
            const name=win.get_meta_window().get_title();
            save('identity',{name,application:app?.get_id(),title:info.get_display_name(),icon:path?.split('/').at(-1)});
            check(name==='Iseul' && info.get_display_name()==='Iseul','launcher and GTK title');
            check(app?.get_id()===info.get_id(),'Shell groups launcher with existing application ID');
            check(path===folder+'/gnome-shell/extensions/'+uuid+'/resources/iseul.png' &&
                GLib.file_test(path,GLib.FileTest.IS_REGULAR),'installed icon reachable');
            // Compare the native pin action to explicit "first" and "only" placements.
            const favorites=registry.get_strv('favorite-apps');
            if (GLib.getenv('DWN_NAMES')) {
                const {getAppFavorites}=await import('resource:///org/gnome/shell/ui/appFavorites.js');
                const manager=getAppFavorites();
                manager.addFavorite(info.get_id());
                await until(()=>manager.isFavorite(info.get_id()),'native pin action');
                const result=registry.get_strv('favorite-apps');
                check(result.length===favorites.length+1&&result.at(-1)===info.get_id()&&
                    favorites.every((item,i)=>result[i]===item),'appended without changing existing favorites');
                await pause(480);
            } else {
                registry.set_strv('favorite-apps',GLib.getenv('DWN_DETAIL')?[info.get_id()]:[info.get_id(),...favorites]);
            }
            await pause(680);
            await shot('iseul');
        }
        await shot(tag);
        win.get_meta_window().delete(global.display.get_current_time_roundtrip?.() || (Math.floor(GLib.get_monotonic_time()/1000)>>>0) || 1);
        await until(()=>!global.get_window_actors().includes(win),tag+' closed');
        await pause(340);
    };
    await open('installed');
    const state=()=>({old:legacy.state,next:record.state,started:!!record.stateObj?.session,
        keys:registry.get_strv('enabled-extensions'),order:Main.extensionManager._extensionOrder.slice()});
    const events=[state()];
    const tell=()=>{events.push(state());save('coexistence',events);};
    const initial=ext.board;
    const before=ext.raw.get_string('wallpaper-uri');
    Main.extensionManager.enableExtension(older);
    await until(()=>legacy.state===1&&!ext.session,'old wins');
    await pause(540);
    tell();
    check(!ext.board&&!ext.panel&&!ext.dock&&!ext.wallpaper,'previous owner released');
    check(initial.entries.size===0,'old actors disposed');
    check(Main.extensionManager._extensionOrder.includes(older),'original live');
    await shot('legacy-active');
    Main.extensionManager.disableExtension(older);
    await until(()=>legacy.state!==1&&ext.board?.entries.size>=6,'Next resumed');
    await pause(830);
    tell();
    check(initial!==ext.board&&ext.raw.get_string('wallpaper-uri')===before,'Next values kept');
    Main.extensionManager.disableExtension(uuid);
    await until(()=>!Main.extensionManager._extensionOrder.includes(uuid),'Next off');
    Main.extensionManager.enableExtension(older);
    await until(()=>legacy.state===1,'legacy active first');
    await pause(650);
    // Extension CSS is loaded even while a checked extension waits for v41.
    // Record the actual native button's style in the running incumbent.
    const styles=[];
    const sample=tag=>{
        const result={tag,panel:Main.panel.style_class};
        for(const name of ['activities','dateMenu','quickSettings']){
            const b=Main.panel.statusArea[name];
            if(!b?.mapped) continue;
            const node=b.get_theme_node();
            result[name]=[node.get_border_radius(0),node.get_transition_duration?.(),b.get_width(),b.get_height()];
        }
        styles.push(result);
        save('waiting-styles',styles);
        return result;
    };
    const alone=sample('original only');
    check(Main.panel.has_style_class_name('dw-ios-panel'),'incumbent styles active');
    const next=await enable();
    await pause(350);
    tell();
    check(!next.session&&!next.board,'Next waits when legacy first');
    const waiting=sample('Next waiting');
    check(!!alone.quickSettings && !!waiting.quickSettings,'old buttons present');
    if(!GLib.getenv('DWN_DETAIL'))for(const key of ['activities','dateMenu','quickSettings'])
        check(JSON.stringify(waiting[key])===JSON.stringify(alone[key]),'incumbent theme kept '+key);
    check(old.get_string('positions')==='{}','v41 coordinates not touched');
    let prev='',zeroTargets=0;
    const sizes=global.stage.connect('before-paint',()=>{
        const targets=[];
        function walk(a,depth,parents){
            if (depth>6||!a.mapped) return;
            const id=a.constructor.name+(a.name?'#'+a.name:'')+(a.style_class?'.'+a.style_class:'');
            const path=parents+'/'+id;
            const effects=a.get_effects?.()??[];
            if(effects.length>0){
                const [w,h]=a.get_transformed_size();
                if((w<1||h<1) && effects.some(e=>e.enabled&&e.constructor.name==='DwnOpticalLens')) zeroTargets++;
                if(w<2||h<2||depth<=3) targets.push([path,a.width,a.height,w,h,
                    effects.map(e=>[e.constructor.name,e.enabled])]);
            }
            for(const child of a.get_children()) walk(child,depth+1,path);
        }
        walk(global.stage,0,'');
        const nextSizes=JSON.stringify(targets);
        if(prev!==nextSizes) {console.log('DWN-SIZES '+nextSizes);prev=nextSizes;}
    });
    Main.extensionManager.disableExtension(older);
    await until(()=>next.board?.entries.size>=6,'Next resumed from waiting');
    await pause(850);
    tell();
    global.stage.disconnect(sizes);
    const panels=next.panel.segments.map(x=>({size:ctx.rect(x.surface.actor),mapped:x.surface.actor.mapped,valid:x.button.has_allocation()}));
    save('panel-rebase',{panels,zeroTargets});
    check(zeroTargets===0,'no empty optical effect targets during rebase');
    check(panels.length===3&&panels.every(p=>p.size[2]>1&&p.size[3]>1&&p.mapped),'all panel segments restored');
    check(next.wallpaper?._renderer?.frameCount>0,'wallpaper and board returned');
    await shot('next-restored');
    await open('reopened');
    const tool=GLib.getenv('DWN_SOURCE')+'/manage.py';
    const manager=async(action,log)=>{
        const command=launch(ctx,['/usr/bin/python3','-B',tool,action],log+'.log');
        await new Promise(resolve=>command.wait_async(null,resolve));
        return command.get_successful();
    };
    check(!await manager('remove','active-guard'),'running uninstall refused');
    Main.extensionManager.disableExtension(uuid);
    await until(()=>!Main.extensionManager._extensionOrder.includes(uuid),'Next off for uninstall');
    await pause(520);
    check(await manager('remove','remove'),'uninstalled after disabling');
    check(!GLib.file_test(entry,GLib.FileTest.EXISTS),'only Next launcher removed');
    check(GLib.file_test(folder+'/desktop-widgets-next/tasks.json',GLib.FileTest.IS_REGULAR),'tasks still on disk');
    check(s.get_string('wallpaper-uri')===before,'settings retained');
    check(await manager('rollback','rollback'),'archived build restored');
    check(GLib.file_test(entry,GLib.FileTest.IS_REGULAR),'launcher present after restore');
    await open('after-rollback');
    check(await manager('status','status'),'post-restore integrity');
}
