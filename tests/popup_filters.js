// Alternate blur implementations on a PRIVATE popup. Do not count these
// readings as unmodified release timings or change any stored setting.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import Shell from 'gi://Shell';
import * as BoxPointer from 'resource:///org/gnome/shell/ui/boxpointer.js';
import {addControls} from './controls.js';

export async function compare(ctx,measure){
    const {dir,ext,s,pause,check,save,shot,rect}=ctx;
    if(!GLib.get_user_data_dir().startsWith(dir+'/')||ctx.reference)
        throw Error('The control requires an isolated candidate');
    const {SceneBlur}=await import(Gio.File.new_for_path(ext.path).get_uri()+'/shell/soften.js');
    s.set_strv('linked-appearance',[]);
    s.set_string('glass-quality','balanced');
    s.set_double('topbar-glass-tint',0);
    const a=addControls(ctx),menu=a.menu,sub=a.wifi.menu;
    const open=()=>menu.open(BoxPointer.PopupAnimation.FULL);
    const close=()=>menu.close(BoxPointer.PopupAnimation.FULL);
    const show=()=>sub.open(BoxPointer.PopupAnimation.FULL);
    const hide=()=>sub.close(BoxPointer.PopupAnimation.FULL);
    const modes=['shell','gaussian','none','none','gaussian','shell'];
    const data={modes,runs:[]};
    let surface,attach,mode='shell',active=0;
    const configure=plate=>{
        if(!(plate.blur instanceof Shell.BlurEffect))throw Error('Expected Shell blur');
        if(plate.view.actor.get_resource_scale()!==1)throw Error('Requires unscaled display');
        plate.blur.set_enabled(mode==='shell');
        if(mode==='gaussian') {
            const trial=new SceneBlur(plate.view.actor);
            trial.radius=15;
        }
        active++;
    };
    try {
        await pause(620);
        open();
        await pause(680);
        surface=ext.panel.polish.menus.get(menu).surface;
        check(surface.actor.mapped&&surface.blur.radius===15,'native menu radius');
        attach=surface.attach;
        surface.attach=function(...args){
            attach.apply(this,args);
            configure(this);
        };
        for(const [i,key] of modes.entries()){
            menu.close(false);
            await pause(615);
            check(!menu.actor.mapped&&!surface.view,'between trials '+i);
            active=0;
            mode=key;
            open();
            await pause(680);
            check(surface.actor.mapped&&active>0,'filter connected '+i);
            const box=rect(menu.box);
            await shot(key+'-'+i);
            await pause(420);
            let last=-1;
            const main=await measure('menu-'+key+'-'+i,4860,t=>{
                const step=Math.min(11,Math.floor(t/400));
                if(step===last)return false;
                last=step;
                (step%2?open:close)();
                return true;
            });
            check(menu.isOpen&&main.requests.length===12&&active>=7,'same menu changes '+i);
            last=-1;
            const fold=await measure('submenu-'+key+'-'+i,4860,t=>{
                const step=Math.min(11,Math.floor(t/400));
                if(step===last)return false;
                last=step;
                (step%2?hide:show)();
                return true;
            });
            check(menu.isOpen&&!sub.isOpen&&fold.requests.length===12,'same submenu changes '+i);
            check(!ext.errors.size&&surface.view&&surface.blur.enabled===(key==='shell'),'filter state '+i);
            data.runs.push({key,i,box,active,scene:rect(surface.view.actor),radius:surface.blur.radius});
            save('popup-filters',data);
        }
    } finally {
        if(surface&&attach)surface.attach=attach;
        menu.close(false);
        a.destroy();
    }
}
