import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as MessageTray from 'resource:///org/gnome/shell/ui/messageTray.js';
import * as EndSession from 'resource:///org/gnome/shell/ui/endSessionDialog.js';
import {devices,normal} from './devices.js';

function groupFor(actor,source) {
    if(actor.source===source&&actor.has_style_class_name?.('message-notification-group')) return actor;
    for(const c of actor.get_children()) {
        const group=groupFor(c,source);
        if(group) return group;
    }
}
export async function exercise(ctx) {
    const {ext,dir,shot,save,pause,uuid,rect,check,s,until}=ctx;
    if(GLib.getenv('DBUS_SYSTEM_BUS_ADDRESS')!==GLib.getenv('DBUS_SESSION_BUS_ADDRESS') ||
       !GLib.get_user_data_dir().startsWith(dir+'/')) throw Error('private bus required');
    const {move,click,key}=devices(ctx);
    await move(480,450);
    await move(640,580,440);
    await normal(ctx);
    const {x:left,y:top,width:W,height:H}=Main.layoutManager.primaryMonitor;
    const snapshots=[];
    const inside=([x,y,w,h])=>x>=left&&y>=top&&w>0&&h>0&&x+w<=left+W+1&&y+h<=top+H+1;
    const date=Main.panel.statusArea.dateMenu.menu;
    const quick=Main.panel.statusArea.quickSettings.menu;
    const source=new MessageTray.Source({title:'Workspace',iconName:'dialog-information-symbolic'});
    Main.messageTray.add(source);
    for(let i=0;i<9;i++) source.addNotification(new MessageTray.Notification({source,
        title:['Weekly plan','Photo library','Design review'][i%3]+'  '+(i+1),
        body:i===8?'Ready for review':'Earlier item · content must be hidden',
        urgency:MessageTray.Urgency.LOW,resident:true}));
    const dialog=Main.layoutManager.modalDialogGroup.get_children().find(d=>d instanceof EndSession.EndSessionDialog);
    check(dialog,'native confirmation dialog exists');
    // Visual-only modal. No session-manager request, no approval action and
    // no countdown on the private bus, even if activation is accidentally sent.
    let confirms=0;
    dialog._confirm=async()=>{confirms++;};
    dialog._startTimer=()=>{};
    dialog._type=0;
    dialog._totalSecondsToStayOpen=60;
    dialog._secondsLeft=60;
    dialog._updateInfo={UpdatePrepared:false,UpdateTriggered:false,PreparedUpgrade:{}};
    dialog._checkBox?.hide();
    for(const theme of ['classic','liquid']) {
        s.set_string('theme-style',theme);
        for(const mode of ['light','dark']) {
            const label=theme+'-'+mode;
            s.set_string('theme-color-mode',mode);
            s.set_string('topbar-mode','inherit');
            await pause(420);
            if(ctx.scenario!=='dialogs'){
            await shot(label+'-desktop');
            ctx.observe?.(label+'-history-open',()=>date.box);
            date.open();
            await pause(670);
            ctx.observe?.();
            const group=groupFor(date.box,source);
            check(group&&!group.expanded,label+' collapsed group');
            const cards=group.get_children().map(c=>c.child).filter(a=>a?.has_style_class_name?.('message'));
            check(cards.length===9,label+' all notifications present');
            const [x,y,w,h]=rect(cards[0]);
            const crop=[x+15,y+6,w-30,h-13];
            check(inside(crop),label+' collapsed card fits');
            await shot(label+'-date');
            await shot(label+'-stack',crop);
            const other=cards.slice(1).flatMap(a=>a.get_children());
            const alphas=other.map(a=>a.opacity);
            other.forEach(a=>a.opacity=0);
            await pause(160);
            await shot(label+'-covered',crop);
            other.forEach((a,i)=>a.opacity=alphas[i]);
            if(ctx.observe) await pause(200);
            ctx.observe?.(label+'-history-expand',()=>cards[2]);
            group.emit('expand-toggle-requested');
            await pause(530);
            check(group.expanded&&!group.has_style_class_name('dwn-stacked'),label+' expanded notifications');
            await shot(label+'-expanded');
            ctx.observe?.(label+'-history-collapse',()=>cards[2]);
            group.emit('expand-toggle-requested');
            await pause(510);
            check(!group.expanded&&group.has_style_class_name('dwn-stacked'),label+' collapsed again');
            ctx.observe?.(label+'-history-close',()=>date.box);
            date.close();
            await pause(350);
            ctx.observe?.();
            quick.open();
            await pause(475);
            const q=rect(quick.box);
            check(quick.isOpen&&inside(q),label+' quick settings fit');
            await shot(label+'-quick');
            quick.close();
            await pause(350);
            }
            for(const [type,name] of (ctx.scenario==='dialogs'?[[0,'logout']]:[[0,'logout'],[1,'shutdown'],[2,'restart']])) {
                dialog._type=type;
                dialog._updateButtons();
                dialog._sync();
                ctx.observe?.(label+'-'+name+'-open',()=>dialog.dialogLayout);
                dialog.open();
                ext.panel.polish.scan();
                await pause(470);
                const actor=dialog.dialogLayout._dialog??dialog.dialogLayout;
                const bounds=rect(actor);
                const controls=dialog.buttonLayout.get_children().filter(b=>b.mapped);
                const xy=controls.map(rect);
                check(actor.mapped&&actor.has_style_class_name('dwn-liquid')===(theme==='liquid'),
                    label+' '+name+' theme');
                check(inside(bounds)&&Math.abs(bounds[0]+bounds[2]/2-left-W/2)<=4,
                    label+' '+name+' centered within monitor');
                check(controls.length>=2&&xy.every(inside),label+' '+name+' buttons');
                for(let i=1;i<xy.length;i++) {
                    const [a,b,u,v]=xy[i-1], [c,d,m,n]=xy[i];
                    check(a+u<=c+1||c+m<=a+1||b+v<=d+1||d+n<=b+1,label+' '+name+' non-overlapping actions');
                }
                check(actor.get_parent().get_children().length===1,label+' '+name+' one native card');
                const plate=ext.panel.polish.cards.get(actor)?.plate?.glass?.actor;
                const backdrop=plate?.mapped?rect(plate):null;
                snapshots.push({theme,mode,name,bounds,xy,backdrop,alpha:actor.get_theme_node().get_background_color().alpha});
                save('dialogs',snapshots);
                await shot(label+'-'+name);
                check(backdrop&&bounds.every((n,i)=>Math.abs(n-backdrop[i])<=1),label+' '+name+' optical layer registered');
                ctx.observe?.(label+'-'+name+'-close',()=>dialog.dialogLayout);
                dialog.close();
                await pause(385);
                ctx.observe?.();
            }
            if(ctx.scenario==='dialogs') continue;
            const osds=Main.osdWindowManager;
            const osd=osds._osdWindows[0];
            osd.setIcon(Gio.ThemedIcon.new('audio-volume-medium-symbolic'));
            osd.setLabel('Preview');
            osd.setLevel(.45);
            osd.show();
            ext.panel.polish.scan();
            await pause(390);
            await shot(label+'-osd');
            check(osd.mapped,label+' volume overlay visible');
            osd.cancel();
            await pause(310);
            const entry=ext.dock.entries.values().next().value;
            const icon=entry.native.dash.getAppIcons().find(a=>a.mapped&&a.app?.get_id());
            const r=rect(icon);
            ctx.observe?.(label+'-tooltip',()=>icon.get_parent().label);
            await move(r[0]+r[2]/2,r[1]+r[3]/2,825);
            await shot(label+'-tooltip');
            check(icon.get_parent().label?.mapped,label+' tooltip visible');
            ctx.observe?.(label+'-context-open',()=>icon._menu?.box);
            await click(icon,3);
            await pause(410);
            check(icon._menu?.isOpen,label+' real dock context menu');
            await shot(label+'-dock-menu');
            ctx.observe?.(label+'-context-close',()=>icon._menu?.box);
            await key(Clutter.KEY_Escape);
            await move(510,605,520);
            ctx.observe?.();
            check(!icon._menu?.isOpen,label+' context menu closed');
        }
    }
    check(confirms===0,'no session action');
    source.destroy();
    if(ctx.scenario==='dialogs'||ctx.observe) return;
    s.set_boolean('motion-enabled',false);
    await pause(260);
    quick.open();
    await pause(42);
    check(!ext.panel.polish.menus.get(quick)?.fold,'reduce motion disables extra folds');
    quick.close();
    await pause(350);
    s.set_boolean('motion-enabled',true);
    for(let i=0;i<9;i++) {
        quick.open();await pause(i%2===0?32:114);
        quick.close();await pause(i%2===0?56:80);
    }
    await pause(580);
    const state=ext.panel.polish.menus.get(quick);
    check(!quick.isOpen&&!state.fold&&!state.surface?.actor.visible,'interrupted menu leaves no backing');
    check(!state.pendingPosition,'no pending placement after interrupted close');
    // Preserve transforms owned by a different extension. Never claim its
    // transition or reset the existing scale/offset during cleanup.
    const owner=state.foldActor;
    const [oldX,oldY]=[owner.scale_x,owner.scale_y];
    const [dx,dy]=[owner.translation_x,owner.translation_y];
    owner.set_scale(.994,.993);
    owner.set_translation(dx+1,dy+2,owner.translation_z);
    try{
        quick.open();
        await pause(300);
        check(!state.fold&&Math.abs(owner.scale_x-.994)<.0002,'foreign menu scale preserved');
        quick.close();
        await pause(320);
        check(!state.fold&&Math.abs(owner.translation_x-dx-1)<.01&&Math.abs(owner.scale_y-.993)<.0002,
            'foreign translation preserved on close');
    }finally{
        owner.set_scale(oldX,oldY);
        owner.set_translation(dx,dy,owner.translation_z);
    }
    await shot('closed');
    check(!global.stage.get_grab_actor(),'modal grabs released');
}
