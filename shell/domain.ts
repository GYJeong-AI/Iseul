import {pack} from './packing.js';

// Pure model shared by the GJS adapter, tests and the frame scheduler.
export const cards = ['calendar', 'todo', 'storage', 'folders', 'network', 'weather', 'music'] as const;
export type Card = typeof cards[number];
export type Point = {x:number, y:number};
export type Rect = Point & {width:number, height:number};
export type Monitor = Rect & {index:number, connector:string, primary:boolean, workArea?:Rect};
export type Anchor = Point & {monitor:number, connector:string};
export type Item = {id:Card, width:number, height:number};
export type Placement = Rect & {id:Card, monitor:number};

export function parseAnchors(json:string):Record<string,Anchor> {
    const data = JSON.parse(json);
    if (!data || typeof data !== 'object' || Array.isArray(data))
        throw new Error('Invalid position map');
    for (const [id, p] of Object.entries(data) as [string, Anchor][]) {
        if (!/^[a-z][a-z0-9-]*$/.test(id) || !p || !Number.isFinite(p.x) || !Number.isFinite(p.y) ||
            !Number.isInteger(p.monitor) || p.monitor < 0 || typeof p.connector !== 'string')
            throw new Error('Invalid saved position');
    }
    return data;
}
const clamp = (n:number, min:number, max:number) => Math.max(min, Math.min(n, max));

export function nearest(outputs:Monitor[], x:number, y:number) {
    let best:Monitor|undefined;
    let distance=Infinity;
    for (const m of outputs) {
        const dx = x - clamp(x, m.x, m.x + m.width - 1);
        const dy = y - clamp(y, m.y, m.y + m.height - 1);
        const squared = dx*dx + dy*dy;
        if (squared < distance) {
            best=m;
            distance=squared;
        }
    }
    return best;
}

export function constrain(point:Point, item:Item, monitor:Monitor, entire=false):Point {
    const a=monitor.workArea ?? monitor;
    const grip=Math.min(a.width, item.width, 84);
    const x=entire ? clamp(point.x, a.x, a.x+a.width-item.width)
        : clamp(point.x, a.x-item.width+grip, a.x+a.width-grip);
    const y=clamp(point.y, a.y, a.y+a.height-(entire ? item.height : Math.min(item.height,52)));
    return {x:Math.round(x), y:Math.round(y)};
}

export function encode(point:Point,item:Item,monitor:Monitor):Anchor {
    const a=monitor.workArea ?? monitor;
    return {monitor:monitor.index,connector:monitor.connector,
        x:(point.x-a.x)/Math.max(1,a.width-item.width),
        y:(point.y-a.y)/Math.max(1,a.height-item.height)};
}

function areaOfOverlap(a:Rect,b:Rect,gap:number) {
    const w=Math.max(0, Math.min(a.x+a.width,b.x+b.width)+gap-Math.max(a.x,b.x));
    const h=Math.max(0, Math.min(a.y+a.height,b.y+b.height)+gap-Math.max(a.y,b.y));
    return w*h;
}

// Try edges instead of walking every logical pixel. Prefer a free 16 px
// gutter, then a narrower gutter before allowing overlap on a small screen.
function vacant(item:Item, monitor:Monitor, occupied:Placement[], origin?:Point):Placement {
    const a=monitor.workArea ?? monitor;
    let cost=Infinity;
    let point={x:a.x,y:a.y};
    for(const gap of origin?[16,8,2,0]:[16]) {
        const xs=new Set([a.x+gap,...occupied.map(o=>o.x+o.width+gap),a.x+a.width-item.width-gap]);
        const ys=new Set([a.y+gap,...occupied.map(o=>o.y+o.height+gap),a.y+a.height-item.height-gap]);
        if(origin) {
            xs.add(origin.x); ys.add(origin.y);
            for(const o of occupied) {
                xs.add(o.x-item.width-gap);
                ys.add(o.y-item.height-gap);
            }
        }
        let found=false;
        for(const y of ys) for(const x of xs) {
            const trial=constrain({x,y},item,monitor,true);
            const handle={...item,...trial};
            const overlap=occupied.reduce((sum,o)=>sum+areaOfOverlap(handle,o,gap),0);
            const preference=origin ? (trial.x-origin.x)**2+(trial.y-origin.y)**2
                : Math.abs(trial.y-a.y-gap)*a.width + Math.abs(trial.x-a.x-gap);
            if(!overlap)found=true;
            const score=overlap*((origin ? a.width**2+a.height**2 : a.width*a.height)+1)+preference;
            if(score<cost) { cost=score; point=trial; }
        }
        if(found)break;
    }
    return {...item,...point,monitor:monitor.index};
}

function collisions(rows:Placement[]) {
    let area=0;
    for(let i=0;i<rows.length;i++) for(let j=0;j<i;j++)area+=areaOfOverlap(rows[i],rows[j],0);
    return area;
}

function automatic(items:Item[],monitor:Monitor):Placement[] {
    const placed:Placement[]=[];
    for(const item of items) placed.push(vacant(item,monitor,placed));
    if(collisions(placed)) return pack(items,monitor.workArea??monitor,monitor.index) ?? placed;
    return placed;
}

// Recompute stable automatic slots without writing synthetic anchors. The
// result survives restarts and matches Studio even after a cancelled drag.
function anchored(items:Item[],monitor:Monitor,fixed:Placement[]):Placement[] {
    if(!fixed.length)return automatic(items,monitor);
    if(fixed.length===items.length)return fixed;
    const ids=new Set(fixed.map(p=>p.id));
    const planned=automatic(items,monitor);
    const placed=fixed.slice(),displaced:Placement[]=[];
    for(const slot of planned) {
        if(ids.has(slot.id))continue;
        if(placed.some(p=>areaOfOverlap(slot,p,0)>0))displaced.push(slot);
        else placed.push(slot);
    }
    for(const slot of displaced)placed.push(vacant(slot,monitor,placed,slot));
    // If the user's choice blocks a large card, another arrangement may be
    // necessary. Never trade a smaller total overlap for a stable empty gap.
    const area=collisions(placed);
    if(area>collisions(fixed)){
        const compact=fixed.slice();
        for(const item of items) if(!ids.has(item.id))compact.push(vacant(item,monitor,compact));
        if(collisions(compact)<area)return compact;
    }
    return placed;
}

// A disconnected output falls back to the primary without rewriting the
// saved connector. Moving a screen does not leak its origins to other cards.
export function layout(items:Item[],outputs:Monitor[],anchors:Record<string,Anchor>):Placement[] {
    if(!outputs.length)return [];
    const primary=outputs.find(m=>m.primary)??outputs[0];
    const fixed:Placement[]=[],remote:Placement[]=[],local:Item[]=[];
    for(const item of items) {
        const saved=anchors[item.id];
        const monitor=saved&&outputs.find(m=>saved.connector?m.connector===saved.connector:m.index===saved.monitor);
        if(!monitor || monitor===primary)local.push(item);
        if(!monitor)continue;
        const a=monitor.workArea??monitor;
        const point=constrain({x:a.x+saved.x*Math.max(0,a.width-item.width),
            y:a.y+saved.y*Math.max(0,a.height-item.height)},item,monitor);
        (monitor===primary?fixed:remote).push({...item,...point,monitor:monitor.index});
    }
    return [...remote,...anchored(local,primary,fixed)];
}

// Integral solution for an underdamped oscillator. Position and velocity
// remain continuous when another input retargets a running spring.
export class Spring {
    value=0;
    velocity=0;
    target=0;
    constructor(private frequency=25,private damping=.81) {}
    snap(to:number) { this.target=this.value=to; this.velocity=0; }
    step(dt:number):boolean {
        const w=this.frequency, k=w*this.damping, beta=Math.sqrt(w*w-k*k);
        const x=this.value-this.target, v=this.velocity;
        const decay=Math.exp(-k*dt), c=Math.cos(beta*dt), s=Math.sin(beta*dt);
        this.value=this.target+decay*(x*c+(v+k*x)*s/beta);
        this.velocity=decay*(v*c-(k*v+w*w*x)*s/beta);
        if (Math.abs(this.value-this.target)<.001 && Math.abs(this.velocity)<.02) {
            this.snap(this.target);
            return false;
        }
        return true;
    }
}

export interface Subscription { interval:number; flags:string; due:number; }
export function dueRequests(requests:Subscription[], now:number) {
    const due=requests.filter(item=>item.due<=now+8);
    for(const item of due) item.due=now+item.interval;
    return {flags:[...new Set(due.map(item=>item.flags).join(''))].join(''),
        next:Math.min(...requests.map(item=>item.due))};
}

export function uncovered(rect:Rect, blockers:Rect[]):boolean {
    // A verified single cover lets the renderer sleep without mistakes at
    // the edges of disjoint windows. Translucent blockers are filtered by the caller.
    return !blockers.some(b=>b.x<=rect.x && b.y<=rect.y && b.x+b.width>=rect.x+rect.width &&
        b.y+b.height>=rect.y+rect.height);
}
