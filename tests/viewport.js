// Real WallpaperView, St.Widget and Clutter actors, declared layouts.
// The display and replug cases separately exercise actual virtual connectors.
export async function exercise(ctx) {
    const {ext,until,check,save}=ctx;
    const adapter=ext.board.adapter;
    const source=await until(()=>adapter.wallpaperSource,'wallpaper frame');
    const primary={x:0,y:0,width:1440,height:900,index:1,connector:'B',primary:true};
    const left={...primary,x:-1440,index:0,connector:'A',primary:false};
    const above={...primary,x:0,y:-900,index:2,connector:'C',primary:false};
    let monitors=[left,primary,above];
    let signal=null, wallpaper=null;
    const fixture={
        wallpaperSource:source,
        getMonitors:()=>monitors,
        connectMonitorsChanged:fn=>{signal=fn;return ()=>{signal=null;};},
        connectWallpaperChanged:fn=>{wallpaper=fn;return ()=>{wallpaper=null;};},
    };
    const view=adapter.createWallpaperView.call(fixture);
    const history=[];
    const move=(x,y)=>view.update({x,y,width:255,height:150,scaleX:1.25,scaleY:1.25});
    const set=items=>{monitors=items;signal();};
    const verify=(reason,...ids)=>{
        const seen=view._items.map(i=>i.monitor.connector);
        history.push({reason,expected:ids,seen});
        check(seen.join()===ids.join() && view.actor.get_n_children()===ids.length,reason);
        check(view._items.every(item=>item.frame.get_parent()===view.actor && item.picture.get_parent()===item.frame),
            'all children owned '+reason);
    };
    try {
        move(65,-715);
        verify('initial screen above','C');
        const first=view._items[0].frame;
        set(monitors.map(m=>({...m})));
        check(first===view._items[0].frame,'unchanged monitor list reused');
        const picture=view._items[0].picture;
        const origin=picture.get_position();
        fixture.wallpaperSource={...source,scaling:'cover',width:1920,height:1080,framing:JSON.stringify({C:{x:0,y:0},changed:{x:1,y:1}})};
        wallpaper();
        const start=picture.get_position();
        set([left,primary,{...above,connector:'changed'}]);
        verify('late connector name changes the crop','changed');
        check(first===view._items[0].frame && picture===view._items[0].picture,'same actor after identity update');
        const end=picture.get_position();
        check(start.some((n,i)=>n!==end[i]),'new connector framing actually applied');
        set([left,primary,above]);
        fixture.wallpaperSource=source;
        wallpaper();
        check(origin.every((n,i)=>n===picture.get_position()[i]),'original framing restored');
        set([left,primary]);
        verify('removed screen targets primary even when second','B');
        const frame=view._items[0].frame;
        move(168,190);
        verify('new primary placement','B');
        check(frame===view._items[0].frame,'no frame destroyed or added during first allocation');
        move(-100,210);
        verify('coverage across a negative origin and a seam','A','B');
        check(view._items.every(i=>i.frame.clip_to_allocation),'clip both sides of seam');
        move(-540,210);
        verify('on the remaining left output','A');
        set([left,primary,above]);
        verify('reconnect without disturbing a visible card','A');
        view.actor.set_position(-8,-8);
        view.preparePlacement(75,-705);
        verify('saved output ready before allocation','C');
        const restored=view._items[0].frame;
        move(65,-715);
        verify('restore saved location','C');
        check(restored===view._items[0].frame,'reconnecting does not resize the parent during allocation');
        view.actor.set_position(0,0);
        set([]);
        verify('temporarily no outputs');
        set([left,primary]);
        verify('new primary after waking up','B');
        set([]);
        set([left]);
        verify('first output if primary metadata unavailable','A');
        move(2700,0);
        verify('ordinary off-screen movement stays uncached');
        move(-650,100);
        verify('negative output with a fractional scale','A');
        check(view._items[0].frame.translation_x===(-1440+650)/1.25,'fractional source translation');
    } finally {
        view.destroy();
        view.destroy();
        save('viewport',history);
    }
    check(!signal&&!wallpaper&&!view._items.length,'disconnect both subscriptions');
}
