import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';

export const now=()=>GLib.get_monotonic_time();
export function devices(ctx) {
    if(!GLib.get_user_data_dir().startsWith(ctx.dir+'/')) throw Error('Requires private session');
    const seat=(global.stage.context?.get_backend()??Clutter.get_default_backend()).get_default_seat();
    const pointer=seat.create_virtual_device(Clutter.InputDeviceType.POINTER_DEVICE);
    const keyboard=seat.create_virtual_device(Clutter.InputDeviceType.KEYBOARD_DEVICE);
    const point=actor=>{
        const [x,y,w,h]=ctx.rect(actor);
        return [Math.round(x+w*.5),Math.round(y+h*.5)];
    };
    let down=false;
    const button=(press,n=1)=>{
        down=press;
        pointer.notify_button(now(),n,press?Clutter.ButtonState.PRESSED:Clutter.ButtonState.RELEASED);
    };
    const move=async(x,y,wait=85)=>{pointer.notify_absolute_motion(now(),x,y);await ctx.pause(wait);};
    const click=async(actor,n=1)=>{
        await move(...(Array.isArray(actor)?actor:point(actor)));
        button(true,n);
        await ctx.pause(60);
        button(false,n);
        await ctx.pause(130);
    };
    const notify=(sym,state)=>keyboard.notify_keyval(now(),sym,state?Clutter.KeyState.PRESSED:Clutter.KeyState.RELEASED);
    const key=async(sym,mod=null)=>{
        if(mod) notify(mod,true);
        notify(sym,true);
        await ctx.pause(28);
        notify(sym,false);
        if(mod) notify(mod,false);
        await ctx.pause(39);
    };
    const text=async s=>{
        for(const chr of s) await key(chr.codePointAt(0));
    };
    const close=()=>{if(down)button(false);};
    return {point,pointer,keyboard,seat,move,click,button,key,notify,text,close};
}

export async function normal(ctx) {
    Main.overview.hide();
    await ctx.until(()=>!Main.overview.visible && !Main.overview.animationInProgress,'normal desktop');
}
