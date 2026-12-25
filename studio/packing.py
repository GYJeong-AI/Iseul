"""Bounded split layout for the seven-card preview. See shell/packing.ts."""
from functools import lru_cache
from math import floor


@lru_cache(maxsize=16)
def packed(entries,width,height):
    if not 0<len(entries)<=7:
        return ()
    if sum(w*h for k,w,h in entries)>width*height:
        return ()
    count=1<<len(entries)
    for gap in (16,10,6,4,2):
        margin=gap//2
        w,h=width-margin*2,height-margin*2
        if sum((x+gap)*(y+gap) for _,x,y in entries)>(w+gap)*(h+gap):
            continue
        table=[[] for i in range(count)]
        for i,(key,x,y) in enumerate(entries):
            table[1<<i].append((x,y,key,None,False))
        for mask in range(3,count):
            if not (mask & (mask-1)):
                continue
            out=table[mask]
            def offer(x,y,first,second,row):
                if x>w or y>h or any(v[0]<=x and v[1]<=y for v in out):
                    return
                out[:]=[v for v in out if v[0]<x or v[1]<y]
                out.append((x,y,first,second,row))
            a=(mask-1)&mask
            while a:
                if a & (mask & -mask):
                    for first in table[a]:
                        for second in table[mask^a]:
                            offer(first[0]+gap+second[0],max(first[1],second[1]),first,second,True)
                            offer(max(first[0],second[0]),first[1]+gap+second[1],first,second,False)
                a=(a-1)&mask
        if not table[-1]: continue
        placements=[]
        def walk(shape,x,y):
            rw,rh,first,second,row=shape
            if second is None:
                placements.append((first,(x,y,rw,rh)))
                return
            walk(first,x,y)
            walk(second,x+(gap+first[0] if row else 0),y+(0 if row else gap+first[1]))
        best=min(table[-1],key=lambda shape:shape[1])
        if best[0]<=w and best[1]<=h:
            walk(best,margin,margin)
            return tuple(placements)
    return ()

# Keep the GTK preview and the compositor deterministic given equal inputs.
# JS rounds ties towards positive infinity, unlike Python's round-to-even.


def _overlap(rect,other,gap=0):
    x,y,w,h=rect
    l,t,u,v=other
    return max(0,min(x+w,l+u)+gap-max(x,l))*max(0,min(y+h,t+v)+gap-max(y,t))


def _area(mapping):
    rows=list(mapping.values())
    return sum(_overlap(row,p) for i,row in enumerate(rows) for p in rows[:i])


def _limit(n,low,high):
    return floor(max(low,min(n,high))+.5)


def _vacant(size,width,height,placed,origin=None):
    w,h=size
    best=float('inf')
    rows=list(placed.values())
    for gap in ((16,8,2,0) if origin else (16,)):
        xs=[gap]+[p[0]+p[2]+gap for p in rows]+[width-w-gap]
        ys=[gap]+[p[1]+p[3]+gap for p in rows]+[height-h-gap]
        if origin:
            xs+=[origin[0]]+[p[0]-w-gap for p in rows]
            ys+=[origin[1]]+[p[1]-h-gap for p in rows]
        found=False
        xs=list(dict.fromkeys(_limit(x,0,width-w) for x in xs))
        ys=list(dict.fromkeys(_limit(y,0,height-h) for y in ys))
        for y in ys:
            for x in xs:
                trial=(x,y,w,h)
                occupied=sum(_overlap(trial,p,gap) for p in rows)
                if not occupied:found=True
                if origin:
                    cost=occupied*(width**2+height**2+1)+(x-origin[0])**2+(y-origin[1])**2
                else:
                    cost=occupied*(width*height+1)+abs(y-gap)*width+abs(x-gap)
                if cost<best:
                    best=cost
                    result=trial
        if found:break
    return result


@lru_cache(maxsize=32)
def _automatic(entries,width,height):
    placed={}
    for key,w,h in entries:placed[key]=_vacant((w,h),width,height,placed)
    if _area(placed):
        fallback=packed(entries,width,height)
        if fallback:return tuple(fallback)
    return tuple(placed.items())


def model(items,width,height,saved):
    """Compute default slots, displacing only those covered by fixed cards."""
    fixed={}
    for key,(w,h) in items.items():
        a=saved.get(key)
        if a:
            grip=min(84,w,width)
            x=_limit(a['x']*max(0,width-w),grip-w,width-grip)
            y=_limit(a['y']*max(0,height-h),0,height-min(52,h))
            fixed[key]=(x,y,w,h)
    if len(fixed)==len(items):return fixed
    default=_automatic(tuple((k,*v) for k,v in items.items()),width,height)
    if not fixed:return dict(default)
    result=fixed.copy()
    displaced=[]
    for key,slot in default:
        if key in fixed:continue
        if any(_overlap(slot,r) for r in result.values()):displaced.append((key,slot))
        else:result[key]=slot
    for key,slot in displaced:result[key]=_vacant(items[key],width,height,result,slot)
    area=_area(result)
    if area>_area(fixed):
        compact=fixed.copy()
        for key,size in items.items():
            if key not in fixed:compact[key]=_vacant(size,width,height,compact)
        if _area(compact)<area:return compact
    return result
