import test from 'node:test';
import assert from 'node:assert/strict';
import {cards,encode,parseAnchors,nearest,constrain,layout,Spring,dueRequests,uncovered}
    from '../build/desktop-widgets-next@local/shell/domain.js';
import {textureCost} from '../build/desktop-widgets-next@local/shell/cache.js';
import {SurfaceSettings} from '../build/desktop-widgets-next@local/shell/settings.js';
import {taskSnapshot,visibleTasks} from '../build/desktop-widgets-next@local/shell/tasks.js';

const main={x:0,y:0,width:1920,height:1080,index:0,connector:'eDP-1',primary:true,
    workArea:{x:0,y:42,width:1920,height:970}};
const left={x:-1280,y:0,width:1280,height:1440,index:1,connector:'DP-3',primary:false};
const card={id:'todo',width:270,height:218};
test('empty and invalid position maps',()=>{
    assert.deepEqual(layout([card],[],{}),[]);
    assert.deepEqual(parseAnchors('{}'),{});
    for(const string of ['[1,2]','null','{','{"todo":{"x":42}}',
        '{"__proto__":{"x":0,"y":0,"monitor":0,"connector":""}}'])
        assert.throws(()=>parseAnchors(string));
});
test('negative origins, normalized saved positions and hotplug do not move the saved card',()=>{
    for(const m of [left,main]){
        for(let x=m.x;x<m.x+m.width;x+=29)for(let y=0;y<m.height;y+=91){
            const point=constrain({x,y},card,m);
            assert.equal(nearest([left,main],x,y),m);
            const anchors={todo:encode(point,card,m)};
            const saved=JSON.stringify(anchors);
            const [recovered]=layout([card],[main,{...left,index:5}],anchors);
            assert.deepEqual([recovered.x,recovered.y],[point.x,point.y]);
            assert.equal(recovered.monitor,m===left?5:0);
            assert.equal(layout([card],[main],anchors)[0].monitor,0);
            assert.equal(JSON.stringify(anchors),saved);
        }
    }
});
test('automatic layout is stable, readable and collision-free when area permits',()=>{
    const items=cards.map((id,i)=>({id,width:i%2?279:241,height:182+13*i}));
    for(const [width,height] of [[1280,800],[1080,1920],[1920,1080],[3840,1080],[1600,1200]]){
        const display={...main,width,height,workArea:{x:0,y:48,width,height:height-107}};
        const positions=layout(items,[display],{});
        assert.deepEqual(layout(items,[display],{}),positions);
        assert.equal(new Set(positions.map(p=>p.id)).size,cards.length);
        for(const a of positions){
            assert.ok(a.x>=0&&a.y>=48&&a.x+a.width<=width&&a.y+a.height<=height-59);
            for(const b of positions)if(a!==b)
                assert.ok(a.x+a.width<=b.x||b.x+b.width<=a.x||a.y+a.height<=b.y||b.y+b.height<=a.y);
        }
    }
});
test('opaque cover requires a full enclosure by one verified client',()=>{
    const rect={x:0,y:0,width:201,height:83};
    assert.ok(!uncovered(rect,[rect]));
    assert.ok(uncovered(rect,[{...rect,width:200}]));
    assert.ok(uncovered(rect,[{...rect,width:183},{...rect,x:182}]));
});
test('texture budget accounts for physical pixels, fractional and mixed output edges',()=>{
    const rect={x:32,y:130,width:218,height:270};
    const a={...main,pixelScale:2},b={...left,pixelScale:1};
    assert.equal(textureCost(rect,[a,b]),(218+4)*(270+4)*4);
    for(const pixelScale of [undefined,.5,1.25,1.5,1.75])
        assert.equal(textureCost(rect,[{...main,pixelScale}]),Infinity);
    assert.equal(textureCost({...rect,x:-2},[a,b]),Infinity);
    assert.equal(textureCost({...rect,y:120.5},[a,b]),Infinity);
});
test('spring reverses continuously and converges at equal time at 60, 120 and 144 Hz',()=>{
    const at=hz=>{
        const s=new Spring();
        s.target=1;
        for(let i=0;i<hz/12;i++)s.step(1/hz);
        const before=[s.value,s.velocity];
        s.target=.3;
        s.step(0);
        assert.ok(Math.abs(before[0]-s.value)<1e-11);
        assert.ok(Math.abs(before[1]-s.velocity)<1e-11);
        for(let i=0;i<hz/6;i++)s.step(1/hz);
        const sample=[s.value,s.velocity];
        for(let i=0;i<hz;i++)s.step(1/hz);
        assert.equal(s.value,.3);
        assert.equal(s.velocity,0);
        assert.equal(s.step(.2),false);
        return sample;
    };
    for(const hz of [120,144])at(hz).forEach((v,i)=>assert.ok(Math.abs(v-at(60)[i])<1e-11));
});
test('combine simultaneous telemetry without replaying missed deadlines',()=>{
    const r=[{interval:1000,flags:'cr',due:1},{interval:500,flags:'rcn',due:8},
        {interval:5000,flags:'v',due:12}];
    assert.deepEqual(dueRequests(r,0),{flags:'crn',next:12});
    assert.deepEqual(dueRequests(r,50000),{flags:'crnv',next:50500});
    assert.deepEqual(dueRequests(r,50001),{flags:'',next:50500});
    assert.equal(dueRequests([],7).next,Infinity);
});
test('relink and unlink preserve independent values and dispatch exactly once',()=>{
    const values={'linked-appearance':['todo'],'linked-type':[],'common-glass-blur':22,
        'todo-glass-blur':4,'common-body-font':'Sans','todo-body-font':'Serif'};
    let callback,updates=0;
    const raw={settings_schema:{list_keys:()=>Object.keys(values)},get_value:k=>values[k],
        get_int:k=>values[k],get_strv:k=>values[k],get_string:k=>values[k],
        connect(sig,cb){callback=cb;return 42;},disconnect(id){assert.equal(id,42);callback=null;}};
    const s=new SurfaceSettings(raw);
    const change=(k,v)=>{values[k]=v;callback(raw,k);};
    const listener=s.connect('changed::todo-glass-blur',()=>updates++);
    assert.equal(s.get_int('todo-glass-blur'),22);
    change('common-glass-blur',8);
    change('linked-appearance',[]);
    change('common-glass-blur',11);
    assert.equal(s.get_int('todo-glass-blur'),4);
    assert.equal(s.get_string('todo-body-font'),'Serif');
    change('linked-type',['todo']);
    assert.equal(s.get_string('todo-body-font'),'Sans');
    assert.equal(updates,2);
    s.disconnect(listener);
    change('todo-glass-blur',6);
    assert.equal(updates,2);
    s.destroy();
    assert.equal(callback,null);
});
test('bounded task pages reject malformed counts or oversized content',()=>{
    const row={text:'Plan',id:'42',createdAt:'2026-08-02T16:15:22Z'};
    const data={version:1,search:'',revision:'x',activeTotal:26,activeOffset:25,
        active:[row],completedOffset:0,completedTotal:0,completed:[],all:26};
    const page=taskSnapshot(JSON.stringify(data));
    assert.deepEqual(visibleTasks(page,false,25),[row]);
    assert.equal(visibleTasks(page,false,20),null);
    assert.deepEqual(visibleTasks(page,true,0),[]);
    for(const bad of [{all:5},{activeOffset:-2},{completedTotal:5000},{active:[{...row,text:' '}]},
        {search:'a'.repeat(501)},{activeOffset:4},{error:'busy'}])
        assert.throws(()=>taskSnapshot(JSON.stringify({...data,...bad})));
});
