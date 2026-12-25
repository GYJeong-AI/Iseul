import test from 'node:test';
import assert from 'node:assert/strict';
import {parseFrameHeader} from '../build/desktop-widgets-next@local/platform/wallpaper/protocol.js';

function frame(magic,w,h,n=w*h*4) {
    const msg=new Uint8Array(16);
    msg.set(new TextEncoder().encode(magic));
    const view=new DataView(msg.buffer);
    [w,h,n].forEach((x,i)=>view.setUint32(4*(i+1),x,true));
    return msg;
}
test('opacity hint is compatible with plain images and progress frames',()=>{
    assert.deepEqual(parseFrameHeader(frame('DWH1',0,0)),{heartbeat:true});
    const photo={width:3840,height:2160,length:3840*2160*4};
    assert.deepEqual(parseFrameHeader(frame('DWF1',3840,2160)),photo);
    assert.deepEqual(parseFrameHeader(frame('DWO1',3840,2160)),{...photo,opaque:true});
    for(const invalid of ['DWO2','DwO1','DWB1','DWG1','DWH1'])assert.throws(()=>parseFrameHeader(frame(invalid,1,1)));
    for(const tag of ['DWF1','DWO1']){
        for(const n of [[0,1],[65536,42],[3841,2160],[34,18,1],[34,18,0]]){
            assert.throws(()=>parseFrameHeader(frame(tag,...n)));
        }
    }
});

test('an opaque band has a bounded offset and retains the complete mmap size',()=>{
    const band=(y,rows,w=3840,h=2160,n=w*h*4)=>frame('DWR1',w | y<<16,h | rows<<16,n);
    for(const [y,rows] of [[0,1],[2159,1],[944,270],[1890,270]]){
        const parsed=parseFrameHeader(band(y,rows));
        assert.deepEqual(parsed,{width:3840,height:2160,length:3840*2160*4,y,rows,opaque:true});
    }
    for(const args of [[0,0],[2159,2],[1,271],[0,1,3841,10],[0,1,32,2161],
                       [0,1,5,10,1],[65535,1],[0,65535],[0,1,0,2]])
        assert.throws(()=>parseFrameHeader(band(...args)));
});
