import {systemMotion,watchSystemMotion} from '../platform/core/shellCompat.js';
import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import {Spring} from './domain.js';

// One native frame clock for all active glass interactions, none when settled.
const pending=new Set();
let ticker=null;
function animate(track) {
    pending.add(track);
    if(ticker) return;
    ticker=new Clutter.Timeline({actor:global.stage,duration:1200,repeat_count:-1});
    ticker.connect('new-frame',(_t,_ms)=>{
        for(const track of pending) {
            if(!track.advance()) pending.delete(track);
        }
        if(!pending.size) stopClock();
    });
    ticker.start();
}
function stopClock() {
    ticker?.stop();
    ticker=null;
}
export function animateEnabled(settings) {
    return systemMotion() && settings.get_boolean('motion-enabled');
}
// The thumb never changes the slider allocation, hit area or native value.
// A new press during release redirects the current spring with its velocity.
export class ThumbMotion {
    constructor(actor,life) {
        this.actor=actor;
        this.spring=new Spring(39,.81);
        life.add(()=>this.reset());
    }
    aim(level) {
        if(this.spring.target===level)return;
        this.spring.target=level;
        if(!pending.has(this))this.last=GLib.get_monotonic_time();
        animate(this);
    }
    advance() {
        const time=GLib.get_monotonic_time();
        const active=this.spring.step(Math.min(.1,Math.max(.001,(time-this.last)/1e6)));
        this.last=time;
        this.actor.queue_repaint();
        return active;
    }
    reset() {
        if(pending.delete(this)&&!pending.size)stopClock();
        this.spring.snap(0);
    }
}
export class Reaction {
    constructor(actor,settings,emit,life) {
        this.current=new Spring(26,.78);
        this.emit=emit;
        this.actor=actor;
        this.settings=settings;
        this.x=0;
        this.y=0;
        actor.track_hover=true;
        const end=()=>this.target(actor.hover ? .38 : 0);
        life.connect(actor,'notify::hover',end);
        life.connect(actor,'captured-event',(_a,event)=>{
            const type=event.type();
            if([Clutter.EventType.BUTTON_PRESS,Clutter.EventType.TOUCH_BEGIN].includes(type)) {
                const [x,y]=event.get_coords();
                const [px,py]=actor.get_transformed_position();
                this.x=(x-px)/Math.max(1,actor.width)*2-1;
                this.y=(y-py)/Math.max(1,actor.height)*2-1;
                this.target(1);
            } else if([Clutter.EventType.BUTTON_RELEASE,Clutter.EventType.TOUCH_END,
                Clutter.EventType.TOUCH_CANCEL].includes(type)) end();
            return Clutter.EVENT_PROPAGATE;
        });
        const settle=()=>{ if(!animateEnabled(settings)) this.stop(); };
        life.connect(settings,'changed::motion-enabled',settle);
        watchSystemMotion(life,settle);
        life.add(()=>this.stop());
    }
    target(value) {
        if(!animateEnabled(this.settings)) return;
        this.current.target=value;
        if(!pending.has(this)) this.last=GLib.get_monotonic_time()/1000;
        animate(this);
    }
    advance() {
        const now=GLib.get_monotonic_time()/1000;
        const active=this.current.step(Math.min(0.1,Math.max(.001,(now-this.last)/1000)));
        this.last=now;
        this.emit(this.current.value,this.x,this.y);
        return active;
    }
    stop() {
        if(pending.delete(this) && !pending.size) stopClock();
        this.current.snap(0);
        this.emit(0,0,0);
    }
}

// Automatic neighbours can move when an anchor takes their slot. Use the
// same stage clock as glass reactions. A drop on an empty slot adds no work.
export class Relocation {
    constructor(actor,life,done) {
        this.actor=actor;
        this.done=done;
        life.add(()=>this.cancel());
    }
    get running(){return pending.has(this);}
    cancel(){
        if(pending.delete(this)&&!pending.size)stopClock();
    }
    place(x,y,smooth){
        const a=this.actor;
        if(!smooth){
            this.cancel();
            if(a.x!==x||a.y!==y)a.set_position(x,y);
            return;
        }
        if(!this.running) {
            if(a.x===x&&a.y===y)return;
            this.x=new Spring(30,.965);
            this.y=new Spring(30,.965);
            this.x.snap(a.x);
            this.y.snap(a.y);
            this.last=GLib.get_monotonic_time();
        }
        this.x.target=x;
        this.y.target=y;
        animate(this);
    }
    advance(){
        const now=GLib.get_monotonic_time();
        const elapsed=Math.min(.1,Math.max(.001,(now-this.last)/1e6));
        this.last=now;
        const position=s=>{
            s.step(elapsed);
            if(Math.abs(s.value-s.target)<.5&&Math.abs(s.velocity)<22)s.snap(s.target);
            return Math.round(s.value);
        };
        const x=position(this.x),y=position(this.y);
        if(this.actor.x!==x||this.actor.y!==y)this.actor.set_position(x,y);
        if(this.x.value!==this.x.target || this.y.value!==this.y.target)return true;
        this.done();
        return false;
    }
}
