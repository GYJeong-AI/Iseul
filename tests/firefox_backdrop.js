// The only writes are to the isolated guest bus. No change to the live desktop.
import GObject from 'gi://GObject';
import {confirmation} from './local_scene.js';
import {fixture} from './window.js';
export async function exercise(ctx) {
    const {startBrowser,stopBrowser,shot,app,check,save,pause,until}=ctx;
    const ocean=await fixture(ctx,1320,820,'ocean');
    const lemon=await fixture(ctx,1320,820,'lemon');
    ocean.position(0,0);lemon.position(0,0);
    const win=await startBrowser('backdrop');
    check(!ocean.win.blur_actor&&!lemon.win.blur_actor,'only Firefox is blurred');
    const records=[];
    const {dialog,noAction}=confirmation(ctx);
    const polish=ctx.ext.panel.polish;
    for(const label of ['static','live','restore']){
        const fixed=label!=='live';
        app.set_boolean('static-blur',fixed);
        await pause(1100);
        await until(()=>win.blur_actor?.mapped,'active blur '+label);
        const layer=win.blur_actor;
        records.push({label,blur:ctx.rect(layer),client:win.get_wm_class()});
        save('layers',records);
        for(const [name,x] of [['gold',0],['blue',1500],['split',720]]){
            lemon.position(x,0);
            await pause(520);
            check(win.blur_actor?.mapped && win.has_focus(),'active '+label+' '+name);
            await shot(label+'-'+name,[140,56,1158,170]);
        }
        if(label!=='restore'){
            dialog._type=1;
            dialog._updateButtons();dialog._sync();
            dialog.open();polish.scan();
            await pause(520);
            try{
                const card=dialog.dialogLayout._dialog??dialog.dialogLayout;
                const plate=polish.cards.get(card)?.plate?.glass;
                const actor=win.get_compositor_private();
                const source=plate?.view?.sources?.get(actor)?.clone?.get_source();
                check(source && source!==actor && source!==layer &&
                    GObject.type_name_from_instance(source)==='MetaSurfaceContainerActorWayland',
                    label+' dialog samples only Firefox foreground');
                check(win.blur_actor?.mapped,label+' original blur remains active');
                await shot(label+'-dialog');
            }finally{
                dialog.close();await pause(400);
            }
            check(win.has_focus(),label+' focus returned');
        }
    }
    noAction();
    await stopBrowser('backdrop');
    await lemon.close();await ocean.close();
}
