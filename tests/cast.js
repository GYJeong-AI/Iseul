import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {record} from './recording.js';
import {devices,normal} from './devices.js';
export async function exercise(ctx) {
    const io=devices(ctx);
    await io.move(225,420,160);
    await io.move(320,530,450);
    await normal(ctx);
    const menu=Main.panel.statusArea.quickSettings.menu;
    try{
        await record(ctx,async mark=>{
            mark('open');
            menu.open(true);
            await ctx.pause(850);
            mark('close');
            menu.close(true);
            for(let i=0;i<31;i++)await io.move(320+i*28,530-4*i,18);
            await ctx.pause(240);
        });
    }finally{menu.close();io.close();}
}
