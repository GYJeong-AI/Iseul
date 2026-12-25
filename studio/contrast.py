"""A local estimate for the preview only. Never read the background of another app."""

_LINEAR=tuple(v/3294.6 if v<=10 else ((v/255+.055)/1.055)**2.4 for v in range(256))

def luminance(color):
    return (.2126*_LINEAR[(color>>16)&255]+.7152*_LINEAR[(color>>8)&255]
            +.0722*_LINEAR[color&255])

def sample(image,box,scale,ink):
    """Lower decile of an inset grid before compositing the foreground."""
    x,y,w,h=box
    x,y,w,h=round(x*scale),round(y*scale),round(w*scale),round(h*scale)
    if w<12 or h<10:return None
    width,height=image.get_width(),image.get_height()
    fg=luminance(int(ink[1:],16))+.05
    image.flush()
    pitch=image.get_stride()//4
    values=[]
    with memoryview(image.get_data()).cast("I") as data:
        for j in (1,2,3,4):
            row=y+h*j//5
            if not 0<=row<height:continue
            for i in (1,2,3,4,5,6,7):
                col=x+w*i//8
                if not 0<=col<width:continue
                pixel=data[pitch*row+col]
                if pixel>>24!=255:continue
                bg=luminance(pixel)+.05
                values.append(max(fg,bg)/min(fg,bg))
    return sorted(values)[len(values)//10] if values else None

def destination(draft,component):
    if draft.get(component+"-text-color")!="auto":
        common=component in draft.get("linked-type")
        key="text-color"
    else:
        common=component in draft.get("linked-appearance")
        key="transparency"
    return ("appearance","common-"+key) if common else (component,component+"-"+key)
