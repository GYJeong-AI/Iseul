// Real date menu, grid, event/clock/weather rows and scroll widgets. Offline
// fixtures for the services absent from the private bus. No system data.
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import GWeather from 'gi://GWeather';
import Shell from 'gi://Shell';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {devices,normal} from './devices.js';

export async function exercise(ctx) {
    const {s,dir,check,pause,save,shot,rect}=ctx;
    if(GLib.getenv('DBUS_SYSTEM_BUS_ADDRESS')!==GLib.getenv('DBUS_SESSION_BUS_ADDRESS') ||
       !GLib.get_user_data_dir().startsWith(dir+'/'))throw Error('private only');
    const menu=Main.panel.statusArea.dateMenu;
    const io=devices(ctx);
    const event=menu._eventsItem;
    const weather=menu._weatherItem;
    const clocks=menu._clocksItem;
    // Explicit minimal-guest case. The default still requires the clocks app
    // and both locations, so a hidden row cannot turn a failure into a pass.
    const withoutClocks=!!GLib.getenv('DWN_DENSE');
    const hasClocks=!!Shell.AppSystem.get_default().lookup_app('org.gnome.clocks.desktop');
    check(hasClocks!==withoutClocks,'expected clocks launcher availability');
    const prior=event._eventSource;
    const locations=new Gio.Settings({schema_id:'org.gnome.shell.world-clocks'});
    const snapshot=locations.get_value('locations');
    const before=weather._getInfos;
    const wave=[];
    try {
        await io.move(610,430,254);
        await normal(ctx);
        const world=GWeather.Location.get_world();
        const cities=['RKSI','EGLL'].map(k=>world.find_by_station_code(k));
        check(cities.every(Boolean),'two station locations');
        locations.set_value('locations',new GLib.Variant('av',cities.map(c=>c.serialize())));
        const times=[8,10,12,14,16].map((hour,i)=>({
            get_value_temp:()=>[true,[2,4,8,9,7][i]],
            get_value_update:()=>[true,Math.trunc(new Date(2026,11,17,hour)/1000)],
            get_symbolic_icon_name:()=>['weather-few-clouds-symbolic','weather-clear-symbolic',
                'weather-overcast-symbolic','weather-showers-symbolic','weather-few-clouds-symbolic'][i]}));
        weather._getInfos=()=>times.slice();
        event._eventSource={hasCalendars:true,isLoading:false,getEvents:day=>
            ['Design review  ·  검토','Build check','Team meeting'].map((summary,i)=>({
                summary,date:new Date(+day+3600000*(9+i*2)),end:new Date(+day+3600000*(10+i*2))}))};
        for(const theme of ['liquid','classic']){
            s.set_string('theme-style',theme);
            for(const mode of ['dark','light']){
                const id=theme+'-'+mode;
                s.set_string('topbar-mode',mode);
                await pause(310);
                await io.click(io.point(menu._clockDisplay));
                await pause(440);
                check(menu.menu.isOpen,'date menu opens '+id);
                const now=new Date();
                const next=new Date(now.getFullYear(),now.getMonth(),now.getDate()+(now.getDate()>25?-1:1));
                const day=menu._calendar.get_children().find(c=>c._date?.toDateString()===next.toDateString());
                check(day&&day.mapped&&day.has_style_class_name('calendar-day'),'another day reachable '+id);
                if(day.reactive){
                    await io.click(io.point(day));
                    await io.move(195,370,270);
                } else menu._calendar.setDate(next);
                await pause(170);
                check(day.has_style_pseudo_class('selected'),'actual selection '+id);
                const selected=rect(day);
                const today=rect(menu._calendar.get_children().find(c=>c._date?.toDateString()===now.toDateString()));
                event._reloadEvents();
                weather.show();
                weather._forecastGrid.show();
                weather._forecastGrid.destroy_all_children();
                weather._titleLabel.remove_style_class_name('no-location');
                weather._titleLabel.text='Weather';
                weather._titleLocation.text='Seoul';
                weather._titleLocation.show();
                weather._addForecasts();
                await pause(395);
                check(event.mapped && event._eventsList.get_n_children()===3,'events '+id);
                if(withoutClocks)
                    check(!clocks.mapped && !clocks.visible,'no unavailable clocks row '+id);
                else
                    check(clocks.mapped && clocks._locations.length===2,'world clocks '+id);
                check(weather.mapped && weather._forecastGrid.get_n_children()===15,'forecasts '+id);
                const scroll=menu._displaysSection;
                const v=scroll.vadjustment??scroll.get_vscroll_bar?.().get_adjustment();
                check(!!v,'scroll available '+id);
                v.value=v.lower;
                await pause(210);
                const blocks=(withoutClocks?[event,weather]:[event,clocks,weather]).map(rect);
                check(blocks.every(([x,y,w,h],i)=>w>0&&h>0&&(!i||blocks[i-1][1]+blocks[i-1][3]<=y+1)),'no overlap '+id);
                await shot(id+'-event');
                if(id==='liquid-dark' && GLib.getenv('DWN_DETAIL')){
                    const direct=day.style;
                    const styles=[
                        'background-color:rgba(68,156,234,.16) !important;box-shadow:inset 0 0 0 2px #449cea;',
                        'border:2px solid #449cea; box-shadow:none;',
                        'border:2px solid #449cea; margin:0; box-shadow:none;',
                        'background-color:rgba(68,156,234,.1) !important; border:2px solid #449cea; box-shadow:none;',
                    ];
                    const states=[];
                    for(const [i,style] of styles.entries()){
                        day.set_style(style);
                        await pause(240);
                        states.push({grid:rect(menu._calendar),day:rect(day)});
                        await shot(id+'-test-'+i);
                    }
                    save('day-variants',states);
                    day.set_style(direct);
                    await pause(280);
                }
                v.value=Math.max(v.lower,v.upper-v.page_size);
                await pause(476);
                await shot(id+'-forecast');
                const lower=rect(weather);
                const vp=rect(scroll);
                wave.push({id,selected,today,clicked:day.reactive,blocks,scroll:vp,lower,max:v.upper-v.page_size,offset:v.value,area:rect(menu.menu.actor)});
                save('agenda',wave);
                check(Math.abs(v.value-(v.upper-v.page_size))<1,'bottom reachable '+id);
                const box=rect(menu.menu.actor);
                check(box[1]+box[3]<=global.stage.height+1,'menu fits '+id);
                await io.click(io.point(menu._date));
                await pause(350);
                await shot(id+'-today');
                menu.menu.close(false);
                await pause(420);
            }
        }
    } finally {
        menu.menu.close(false);
        event._eventSource=prior;
        weather._getInfos=before;
        locations.set_value('locations',snapshot);
        io.close();
    }
}
