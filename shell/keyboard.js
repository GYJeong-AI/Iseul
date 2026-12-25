import Clutter from 'gi://Clutter';
import St from 'gi://St';
import {cards} from './domain.js';

// Use GNOME's existing switcher. Do not install a global shortcut. Tab and
// F6 belong to the board only while a control inside it owns keyboard focus.
export function connectKeyboard(board) {
    const {adapter,life,entries}=board;
    const group=adapter.widgetGroup;
    const tiles=()=>cards.map(id=>entries.get(id)?.tile).filter(tile=>tile?.actor.mapped && tile.active!==false);
    const focus=control=>{
        if(control instanceof St.Entry) adapter.focus(control.clutter_text);
        else control?.grab_key_focus();
    };
    const enter=timestamp=>{
        if(life.destroyed || !group.mapped) return;
        const target=tiles()[0]?.title;
        if(!target) return;
        adapter.beginKeyboard(timestamp);
        focus(target);
    };
    life.add(adapter.registerKeyboard(enter));
    // The full-stage container must stay non-reactive (desktop clicks
    // pass through). Mutter skips it on the bubble path, so install this
    // one shared handler on each card instead.
    return (_card,event)=>{
        const current=global.stage.get_key_focus();
        if(!current || !group.contains(current) || global.stage.get_grab_actor())
            return Clutter.EVENT_PROPAGATE;
        const key=event.get_key_symbol();
        const state=event.get_state();
        const M=Clutter.ModifierType;
        if(state & (M.CONTROL_MASK|M.MOD1_MASK|M.ALT_MASK|M.SUPER_MASK|M.META_MASK)) return Clutter.EVENT_PROPAGATE;
        if(key===Clutter.KEY_Escape){
            adapter.leaveKeyboard(event.get_time());
            return Clutter.EVENT_STOP;
        }
        if(![Clutter.KEY_Tab,Clutter.KEY_ISO_Left_Tab,Clutter.KEY_F6].includes(key))
            return Clutter.EVENT_PROPAGATE;
        const order=tiles();
        const backwards=!!(state&M.SHIFT_MASK) || key===Clutter.KEY_ISO_Left_Tab;
        const next=(items,at)=>{
            if(!items.length) return;
            if(at<0) focus(backwards?items.at(-1):items[0]);
            else focus(items[(at+items.length+(backwards?-1:1))%items.length]);
        };
        if(key===Clutter.KEY_F6) {
            next(order.map(t=>t.title),order.findIndex(t=>t.actor.contains(current)));
        } else {
            const items=[];
            const collect=actor=>{
                if(!actor.mapped) return;
                if(actor instanceof St.Widget && actor.can_focus) {
                    items.push(actor);
                    return;
                }
                for(const child of actor.get_children()) collect(child);
            };
            for(const tile of order) collect(tile.actor);
            next(items,items.findIndex(a=>a===current || a.contains(current)));
        }
        return Clutter.EVENT_STOP;
    };
}
