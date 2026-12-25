// Replay layout during Shell's login zoom. A plate is a uiGroup sibling
// of panelBox and must never retain a position in scaled stage coordinates.
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import Gio from 'gi://Gio';
import {devices,normal} from './devices.js';

export async function exercise(ctx) {
    const {s,ext,check,rect,save,shot,pause}=ctx;
    const ui=Main.uiGroup;
    const saved=[ui.scale_x,ui.scale_y],pivot=ui.get_pivot_point();
    const menu=Main.panel.statusArea.dateMenu;
    const clock=menu._clockDisplay;
    const desktop=new Gio.Settings({schema_id:'org.gnome.desktop.interface'});
    const seconds=desktop.get_boolean('clock-show-seconds');
    const initial=clock.text;
    const rows=[];
    const io=devices(ctx);
    const measure=tag=>{
        const [,y,,h]=rect(Main.panel);
        for(const segment of ext.panel.segments) {
            const [left,,width]=rect(segment.button);
            const [x,top,w,height]=rect(segment.surface.actor);
            rows.push({tag,center:segment.button===Main.panel._centerBox,left,x,top,y,w,height,
                dx:x-left,dy:top+height/2-(y+h/2),dw:w-width});
        }
        save('origins',rows);
    };
    try {
        await normal(ctx);
        // A live seconds tick could accidentally repair the stale allocation
        // in the reference build by changing the width of the label.
        desktop.set_boolean('clock-show-seconds',false);
        await io.move(430,410,100);
        s.set_string('topbar-mode','dark');
        s.set_int('topbar-height',26);
        s.set_int('topbar-body-size',13);
        clock.text='12월 20일 (일)  01:09:04';
        await pause(420);
        const [left,,width]=rect(Main.panel._centerBox);
        const area=[left-46,0,width+92,Math.min(300,Math.ceil(global.screen_height/8)+54)];
        measure('initial');
        ui.set_pivot_point(.5,.5);
        for (const scale of [.75,.875,1]) {
            ui.set_scale(scale,scale);
            if(scale===.75)for(const segment of ext.panel.segments)segment.position();
            await pause(110);
            measure('zoom'+scale);
        }
        await shot('restored',area);
        check(rows.some(r=>r.center),'clock segment present');
        for(const row of rows)
            check(Math.max(Math.abs(row.dx),Math.abs(row.dy),Math.abs(row.dw))<=1,'aligned '+JSON.stringify(row));
        await io.click(io.point(clock));
        await pause(350);
        check(menu.menu.isOpen,'clock opens after zoom');
        menu.menu.close(false);
    } finally {
        ui.set_scale(...saved);
        ui.set_pivot_point(...pivot);
        clock.text=initial;
        desktop.set_boolean('clock-show-seconds',seconds);
        io.close();
    }
}

// Capture before the shared lab setup opens overview or changes settings,
// either of which can incidentally trigger a fresh panel allocation.
export async function login({uuid,rect,check,save,shot,pause}) {
    await pause(140);
    const panel=Main.extensionManager.lookup(uuid)?.stateObj?.panel;
    check(panel?.segments.length===3,'all segments present at login');
    const [,y,,height]=rect(Main.panel);
    const rows=panel.segments.map(({button,surface})=>{
        const [x,,width]=rect(button);
        const [l,t,w,h]=rect(surface.actor);
        return {x,l,t,y,w,h,dx:l-x,dy:t+h/2-y-height/2,dw:w-width,mapped:surface.actor.mapped};
    });
    save('login',rows);
    const [left,,width]=rect(Main.panel._centerBox);
    await shot('login',[left-48,y,width+96,Math.ceil(global.screen_height/8)+60]);
    for(const row of rows)
        check(row.mapped && Math.max(Math.abs(row.dx),Math.abs(row.dy),Math.abs(row.dw))<=1,
            'login alignment '+JSON.stringify(row));
}
