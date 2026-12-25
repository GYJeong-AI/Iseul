import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
import GObject from 'gi://GObject';
import {fixture} from './window.js';

const bms='blur-my-shell@aunetx';
const type=a=>a?GObject.type_name_from_instance(a):'absent';

export async function exercise(ctx) {
    const {check,save,pause,until,ext,shot,s}=ctx;
    check(GLib.getenv('DWN_BLUR')==='1','private blur extension present');
    const schema=Gio.SettingsSchemaSource.new_from_directory(
        GLib.get_user_data_dir()+'/gnome-shell/extensions/'+bms+'/schemas',
        Gio.SettingsSchemaSource.get_default(),false);
    const group=sub=>new Gio.Settings({settings_schema:schema.lookup('org.gnome.shell.extensions.blur-my-shell.'+sub,false)});
    for(const p of ['overview','appfolder','panel','dash-to-dock','screenshot','lockscreen','window-list','popup'])
        group(p).set_boolean('blur',false);
    const app=group('applications');
    for(const [k,v] of Object.entries({'static-blur':false,'enable-all':true,'dynamic-opacity':false,blur:true}))
        app.set_boolean(k,v);
    app.set_int('opacity',220);
    if(GLib.getenv('DWN_DETAIL')){
        const {probe}=await import('./blur_motion.js');
        return probe(ctx,app,bms);
    }
    const f=await fixture(ctx);
    const {actor,win}=f;
    f.position(f.width-680,-12);
    await pause(380);
    const list=[];
    const back=()=>ext.panel?.segments.at(-1)?.surface?.view;
    function read(tag) {
        const clone=back()?.sources?.get(actor);
        const children=actor.get_children().map(c=>({type:type(c),name:c.name,opacity:c.opacity,rect:ctx.rect(c)}));
        const data={tag,children,view:!!back(),src:type(clone?.drawable),sampledBlur:!!(clone?.drawable===actor&&win.blur_actor),
            originalBlur:!!win.blur_actor?.mapped,sourceOpacity:clone?.drawable?.opacity,win:ctx.rect(actor)};
        list.push(data);
        save('blur',list);
        return data;
    }
    check(read('plain').src!=='absent','live frame under right bar');
    Main.extensionManager.enableExtension(bms);
    await until(()=>Main.extensionManager.lookup(bms)?.state===1,'blur extension loaded');
    await until(()=>win.blur_actor?.mapped,'application blur active');
    for(const mode of ['dynamic','static']) {
        if(mode==='static') app.set_boolean('static-blur',true);
        await pause(750);
        const entry=read(mode);
        check(entry.originalBlur && entry.children.some(c=>c.opacity===220),'original '+mode+' opacity');
        await shot('blur-'+mode);
        for(let i=0;i<12;i++) {
            f.position(f.width-680-(i%2)*28,-12);
            await pause(27);
        }
        f.position(f.width-680,-12);
        await pause(200);
        read(mode+'-settled');
        for(let i=0;i<6;i++) await shot(mode+'-'+i,[f.width-256,37,224,70]);
    }
    actor.scale_x=0.88;
    await pause(220);
    const transformed=read('transformed');
    check(transformed.src==='absent' && transformed.originalBlur,'transformed backdrop not cloned');
    actor.scale_x=1;
    await pause(210);
    check(!read('normal').sampledBlur,'normal scale resumes');
    s.set_boolean('safe-backdrop',true);
    await pause(300);
    const safe=read('safe');
    check(!safe.sampledBlur&&safe.originalBlur,'safe mode retains app backdrop');
    s.set_boolean('safe-backdrop',false);
    await pause(360);
    app.set_boolean('blur',false);
    await until(()=>!win.blur_actor,'blur disabled');
    await pause(490);
    check(read('detached').children.every(c=>c.opacity===255),'opacity restored');
    Main.extensionManager.disableExtension(bms);
    await pause(420);
    await f.close();
    for(const item of list.filter(i=>i.originalBlur && !['safe','transformed'].includes(i.tag)))
        check(!item.sampledBlur && item.src==='MetaSurfaceContainerActorWayland' &&
            item.sourceOpacity===220,'only sample the client surface '+item.tag);
}
