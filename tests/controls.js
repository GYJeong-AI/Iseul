// No hardware changes in this private session. Use GNOME's actual classes
// with local, unbound values because login1, NetworkManager and audio are absent.
import GLib from 'gi://GLib';
import Clutter from 'gi://Clutter';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as Quick from 'resource:///org/gnome/shell/ui/quickSettings.js';
import * as Popup from 'resource:///org/gnome/shell/ui/popupMenu.js';
import {normal,devices} from './devices.js';
import {record} from './recording.js';

export function addControls(ctx) {
    const menu=Main.panel.statusArea.quickSettings.menu;
    const volume=new Quick.QuickSlider({icon_name:'audio-volume-medium-symbolic',menu_enabled:true});
    const luminance=new Quick.QuickSlider({icon_name:'display-brightness-symbolic'});
    const wifi=new Quick.QuickMenuToggle({title:'Wi-Fi',subtitle:'Workspace',toggle_mode:true,
        icon_name:'network-wireless-signal-excellent-symbolic',checked:true});
    const bluetooth=new Quick.QuickMenuToggle({title:'Bluetooth',subtitle:'Headphones',toggle_mode:true,
        icon_name:'bluetooth-active-symbolic',checked:false});
    const other=new Quick.QuickToggle({title:'Night Light',toggle_mode:true,icon_name:'night-light-symbolic'});
    volume.menu.setHeader('audio-speakers-symbolic','Sound');
    volume.menu.addMenuItem(new Popup.PopupMenuItem('Headphones'));
    wifi.menu.setHeader('network-wireless-symbolic','Wi-Fi');
    wifi.menu.addMenuItem(new Popup.PopupMenuItem('Workspace'));
    wifi.menu.addMenuItem(new Popup.PopupSwitchMenuItem('Auto-connect',true));
    volume.slider.value=.28;
    luminance.slider.value=.64;
    const all=[volume,luminance,wifi,bluetooth,other];
    for(const a of all)menu.addItem(a,a.slider?2:1);
    ctx.ext.panel.polish.scan();
    return {menu,volume,luminance,wifi,bluetooth,other,all,destroy:()=>{
        for(const a of all)a.destroy();
    }};
}
export async function exercise(ctx){
    const {check,rect,save,pause,s,shot}=ctx;
    const io=devices(ctx);
    const {menu,volume,luminance,wifi,bluetooth,other,destroy}=addControls(ctx);
    const slider=volume.slider;
    const date=Main.panel.statusArea.dateMenu.menu;
    const geometry={};
    let begins=0,ends=0;
    slider.connect('drag-begin',()=>begins++);
    slider.connect('drag-end',()=>ends++);
    const set=mode=>{s.set_string('theme-color-mode',mode);s.set_string('topbar-mode','inherit');};
    s.set_strv('linked-appearance',[]);
    s.set_double('topbar-glass-tint',0);
    s.set_int('topbar-glass-blur',24);
    await io.move(590,548,390);
    await normal(ctx);
    const point=f=>{
        const [x,y,w,h]=rect(slider);
        const r=slider.get_theme_node().get_length('-slider-handle-radius');
        return [x+Math.round(r+f*(w-2*r)),y+Math.round(h/2)];
    };
    const frame=()=>({value:slider.value,held:slider.has_style_class_name('dwn-glass-slider-held'),
        slider:slider.mapped?rect(slider):null,open:menu.isOpen,scale:menu.box.scale_x*menu._boxPointer.scale_x*(menu.actor===menu._boxPointer?1:menu.actor.scale_x),opacity:menu.actor.opacity});
    const inspect=async(name)=>{
        const found={};
        const walk=a=>{
            if(!a.mapped)return;
            for(const k of ['calendar','events-button','world-clocks-button','datemenu-today-button','quick-slider',
                'quick-toggle-has-menu','quick-toggle','slider','toggle-switch']){
                if(a.has_style_class_name?.(k))(found[k]??=[]).push(rect(a));
            }
            for(const c of a.get_children())walk(c);
        };
        const node=menu.isOpen?menu:date;
        walk(node.box);
        geometry[name]={box:rect(node.box),...found,slider:frame(),wifi:wifi.checked,
            overlay:wifi.menu.isOpen?rect(wifi.menu.box):null,grid:menu.isOpen?rect(menu._grid):null};
        save('controls',geometry);
        await shot(name);
    };
    const animate=async mark=>{
        mark('open');menu.open(true);await pause(550);
        mark('start');await io.move(...point(.28),160);io.button(true);
        await pause(220);
        for(let i=0;i<=48;i++)await io.move(...point(.28+.52*Math.sin(i*Math.PI/48)),16);
        mark('end');io.button(false);
        await pause(390);
        mark('toggle');
        await io.click(other);
        await pause(165);
        await io.click(other);
        await pause(260);
        mark('close');menu.close(true);await pause(440);
        mark('date-open');date.open(true);await pause(660);
        mark('date-close');date.close(true);await pause(430);
    };
    try {
        for(const mode of ['light','dark']){
            set(mode);await pause(290);
            date.open();await pause(660);await inspect(mode+'-date');date.close();await pause(380);
            menu.open();await pause(680);
            check(slider.mapped&&wifi.mapped,'controls mapped '+mode);
            await inspect(mode+'-rest');
            await io.move(...point(.28),220);
            io.button(true);
            await io.move(...point(.57),340);
            await inspect(mode+'-drag');
            check(slider.value>.51 && slider.value<.65,'drag follows pointer '+mode);
            io.button(false);await pause(370);
            check(ends===begins && ends>0,'native drag ended '+mode);
            const v=slider.value;
            slider.grab_key_focus();
            await io.key(Clutter.KEY_Right);await pause(210);
            check(slider.value>v,'keyboard increases value '+mode);
            await inspect(mode+'-focus');
            await io.click(wifi._menuButton);
            await pause(470);
            check(wifi.menu.isOpen,'native submenu '+mode);
            await inspect(mode+'-submenu');
            const {grid,overlay}=geometry[mode+'-submenu'];
            if(!ctx.reference)
                check(overlay[0]>=grid[0]-1 && overlay[0]+overlay[2]<=grid[0]+grid[2]+1,
                      'submenu fits the native grid '+mode);
            wifi.menu.close();await pause(390);
            await io.click(wifi._box.get_first_child());
            await pause(315);
            check(!wifi.checked,'native segmented toggle '+mode);
            wifi.checked=true;
            slider.maximum_value=1.5;
            slider.overdrive_start=1;
            slider.value=.70;
            await pause(240);await inspect(mode+'-safe-level');
            slider.value=1.24;
            await pause(240);await inspect(mode+'-overdrive');
            slider.value=.28;slider.maximum_value=1;
            await io.move(703,589,250);
            menu.close();await pause(430);
        }
        if(GLib.getenv('DWN_CAPTURE'))await record(ctx,animate,frame);
        s.set_boolean('motion-enabled',false);
        menu.open();await pause(480);
        await io.move(...point(.31));io.button(true);
        await io.move(...point(.1),240);
        check(!frame().held,'reduced motion suppresses swelling');
        io.button(false);
        await pause(290);
        check(slider.value<.15,'reduced motion input intact');
        check(ends===begins,'all native drag signals balanced');
        menu.close();
        await pause(360);
        for(const v of [0,1,.5]){
            slider.value=v;
            menu.open();await pause(390);await inspect('limit-'+v);menu.close();await pause(330);
        }
        check(!global.stage.get_grab_actor(),'pointer released');
    } finally {
        io.close();
        menu.close();
        date.close();
        destroy();
    }
}
