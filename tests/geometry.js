import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import GLib from 'gi://GLib';
import St from 'gi://St';
import Gio from 'gi://Gio';

const overlap=([x,y,w,h],[X,Y,W,H])=>Math.max(0,Math.min(x+w,X+W)-Math.max(x,X))*
    Math.max(0,Math.min(y+h,Y+H)-Math.max(y,Y));
function labels(actor,rows=[]) {
    if(!actor.mapped || !actor.visible) return rows;
    if(actor instanceof St.Label) {
        const layout=actor.clutter_text.get_layout();
        const [width,height]=layout.get_pixel_size();
        const text=actor.text;
        if(text && (layout.is_ellipsized()||height>actor.height+1))
            rows.push({text,height,width,actual:[actor.width,actor.height],ellipsized:layout.is_ellipsized()});
    }
    for(const child of actor.get_children()) labels(child,rows);
    return rows;
}
export async function exercise(ctx) {
    const {ext,s,actor,rect,pause,until,check,save,shot,entries}=ctx;
    const engine=ext.board.context.engine;
    const panel=ext.panel;
    const adapter=ext.board.adapter;
    const rows=[];
    const metrics=async tag=>{
        await pause(650);
        const panels=panel.segments.map(p=>rect(p.surface.actor));
        const widgets=Object.fromEntries([...entries().keys()].map(k=>[k,rect(actor(k))]));
        const seen=Object.keys(widgets);
        const clips=[],pairs=[];
        for(const id of seen) {
            const clipped=labels(actor(id));
            if(clipped.length) clips.push({id,clipped});
            for(const other of seen) {
                if(id<other && overlap(widgets[id],widgets[other])>0)
                    pairs.push([id,other,overlap(widgets[id],widgets[other])]);
            }
        }
        const clock=Main.panel.statusArea.dateMenu?._clockDisplay;
        const font=label=>label?.get_theme_node().get_font()?.to_string();
        const data={tag,panels,widgets,clips,pairs,clock:font(clock),clockWidth:clock?.width,
            cpu:font(panel.statements.get('cpu').icon),metrics:[...panel.statements.entries()].filter(r=>r[1].icon.visible).map(r=>r[0]),
            panelClips:labels(Main.panel),compact:panel.compact.visible,monitors:adapter.getMonitors(),
            scale:St.ThemeContext.get_for_stage(global.stage).scale_factor,engineConsumers:engine.count,
            seconds:GLib.get_monotonic_time()/1000000};
        rows.push(data);
        save('layout',rows);
        if(!tag.includes('stable')) await shot(tag);
        check(!overlap(panels[1],panels[2])&&!overlap(panels[0],panels[1]),tag+' panel segments disjoint');
        if(tag==='initial') check(!pairs.length,tag+' automatic placing without overlap');
        return data;
    };
    s.set_boolean('music-visible',true);
    s.set_string('ui-language','ko');
    await pause(540);
    for(const k of ['cpu','ram','gpu','vram']) s.set_boolean('topbar-show-'+k,true);
    const initial=await metrics('initial');
    const gpu=await until(()=>engine.graphics.pipe?.process,'gpu process');
    const sys=await until(()=>engine.system.pipe?.process,'cpu process');
    const gfxPid=gpu.get_identifier();
    panel.set('cpu',1);
    panel.set('ram',9);
    const a=await metrics('stable-1');
    panel.set('cpu',100);
    panel.set('ram',100);
    const b=await metrics('stable-100');
    check(Math.abs(a.panels[2][2]-b.panels[2][2])<=1,'stable panel width');
    s.set_boolean('topbar-show-gpu',false);
    await pause(120);
    check(engine.graphics.pipe.process===gpu,'vram keeps driver, no process churn');
    s.set_boolean('topbar-show-vram',false);
    await until(()=>!engine.graphics.pipe && !GLib.file_test('/proc/'+gfxPid,GLib.FileTest.EXISTS),'gpu process exited');
    check(engine.system.pipe?.process===sys,'gpu release preserves CPU baseline');
    s.set_boolean('topbar-show-gpu',true);
    s.set_boolean('topbar-show-vram',true);
    await until(()=>engine.graphics.pipe?.process,'driver process restored');
    check(engine.graphics.pipe.process!==gpu,'GPU restarts only on demand');
    s.set_int('topbar-body-size',28);
    s.set_int('topbar-height',24);
    s.set_string('ui-language','ja');
    const larger=await metrics('large-type');
    check(larger.panels[1][3]>initial.panels[1][3] && !larger.panelClips.length,'font change gets room');
    if(initial.monitors[0].width<=1400)
        check(larger.metrics.length<initial.metrics.length || larger.compact,'large typography uses menu for overflow');
    check(larger.clock!==initial.clock && larger.cpu!==initial.cpu,'size applied to both clock and readings');
    s.set_int('topbar-body-size',13);
    s.set_int('topbar-height',28);
    s.set_string('ui-language','en');
    s.set_boolean('motion-enabled',false);
    s.set_double('widget-scale',.85);
    const small=await metrics('compact');
    check(small.metrics.join()===initial.metrics.join(),'normal metric capacity restored');
    s.set_double('widget-scale',1.25);
    const bigger=await metrics('enlarged');
    if(initial.monitors[0].width===1024 && initial.scale===1 && Number(GLib.getenv('DWN_TEXT_SCALE'))===1)
        check(!bigger.pairs.length,'compact packing retains all seven cards');
    s.set_double('widget-scale',1);
    const a11y=new Gio.Settings({schema_id:'org.gnome.desktop.a11y.interface'});
    a11y.set_boolean('high-contrast',true);
    await until(()=>St.Settings.get().high_contrast,'high contrast');
    await metrics('contrast');
    check(!entries().get('storage').surface.mask, 'high contrast releases optics');
    a11y.set_boolean('high-contrast',false);
    await until(()=>!St.Settings.get().high_contrast,'restore contrast');
    const outputs=adapter.getMonitors();
    if(outputs.length>1) {
        const out=outputs.find(m=>!m.primary);
        const location=out.workArea;
        ext.board.move(actor('todo'),location.x+80,location.y+90);
        ext.board.save('todo',actor('todo'));
        const encoded=JSON.parse(s.get_string('positions')).todo;
        const next=await metrics('secondary');
        const [x,y]=next.widgets.todo;
        check(x===location.x+80 && y===location.y+90,'secondary placement to pixel');
        check(encoded.monitor===out.index && !!encoded.connector,'secondary connector persisted');
        await shot('secondary-desktop',[out.x,out.y,out.width,out.height]);
        s.set_boolean('todo-visible',false);
        await pause(150);
        s.set_boolean('todo-visible',true);
        await pause(530);
        check(Math.abs(rect(actor('todo'))[0]-x)<1,'restored after widget redisplay');
    }
    s.set_boolean('theme-enabled',false);
    await pause(350);
    check(!ext.panel&&!ext.dock,'theme detaches native controls');
    check(!engine.graphics.pipe,'gpu released without panel');
    s.set_boolean('theme-enabled',true);
    await pause(500);
    check(ext.panel && ext.dock && engine.count<=3, 'bounded consumers after theme return');
}
