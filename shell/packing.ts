// Seven widgets give at most 127 subsets. For a crowded desktop retain
// the Pareto frontier of width/height for horizontal and vertical splits.
// Never reorder user-saved anchors, scale text or write auto positions.
import type {Item,Point,Rect,Placement} from './domain.js';

interface Shape {
    width:number;
    height:number;
    item?:Item;
    first?:Shape;
    second?:Shape;
    row?:boolean;
}

export function pack(items:Item[], bounds:Rect, monitor:number):Placement[]|null {
    if(!items.length || items.length>7) return null;
    const area=items.reduce((total,v)=>total+v.width*v.height,0);
    if(area>bounds.width*bounds.height || items.some(v=>v.width>bounds.width||v.height>bounds.height))
        return null;
    const count=1<<items.length;
    for(const gap of [16,10,6,4,2]) {
        const margin=Math.floor(gap/2);
        const w=bounds.width-margin*2,h=bounds.height-margin*2;
        if(items.reduce((total,v)=>total+(v.width+gap)*(v.height+gap),0)>(w+gap)*(h+gap)) continue;
        const table:Shape[][]=Array.from({length:count},()=>[]);
        for(let id=0;id<items.length;id++) {
            const item=items[id];
            table[1<<id].push({width:item.width,height:item.height,item});
        }
        for(let mask=3;mask<count;mask++) {
            if((mask & (mask-1))===0) continue;
            const out=table[mask];
            const offer=(width:number,height:number,first:Shape,second:Shape,row:boolean)=>{
                if(width>w || height>h) return;
                for(const s of out) if(s.width<=width && s.height<=height) return;
                for(let i=out.length-1;i>=0;i--) {
                    if(out[i].width>=width && out[i].height>=height) out.splice(i,1);
                }
                out.push({width,height,first,second,row});
            };
            // Break ties in original order. Only examine each partition once.
            for(let a=(mask-1)&mask;a>0;a=(a-1)&mask) {
                if(!(a & (mask & -mask))) continue;
                for(const first of table[a]) for(const second of table[mask^a]) {
                    offer(first.width+second.width+gap,Math.max(first.height,second.height),first,second,true);
                    offer(Math.max(first.width,second.width),first.height+second.height+gap,first,second,false);
                }
            }
        }
        const options=table[count-1];
        if(!options.length) continue;
        const out:Placement[]=[];
        const walk=(shape:Shape,point:Point)=>{
            if(shape.item) { out.push({...point,...shape.item,monitor}); return; }
            const first=shape.first!;
            walk(first,point);
            walk(shape.second!,{x:point.x+(shape.row?first.width+gap:0),y:point.y+(shape.row?0:first.height+gap)});
        };
        const preferred=options.reduce((a,b)=>a.height<=b.height?a:b);
        if(preferred.width>w || preferred.height>h) continue;
        walk(preferred,{x:bounds.x+margin,y:bounds.y+margin});
        return out;
    }
    return null;
}
