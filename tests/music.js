import {devices,normal} from './devices.js';
import {Player} from './mpris.js';

export async function exercise(ctx) {
    const {s,shot,pause,entries,check,save,until}=ctx;
    const io=devices(ctx);
    const metrics={};
    const first=new Player('Shore');
    const others=[];
    try {
        await io.move(630,330,100);
        await io.move(700,410,360);
        await normal(ctx);
        s.set_boolean('music-visible',true);
        const widget=await until(()=>entries().get('music')?.tile,'music widget');
        await until(()=>widget.playing&&widget.track.text==='Shore','MPRIS monitor');
        await pause(310);
        check(widget.artist.text.includes('Wave'),'artist displayed');
        check(widget.time.text.includes('3:58'),'duration from microseconds');
        const click=name=>io.click(widget.buttons.get(name));
        const sample=tag=>{
            const text=widget.time.text;
            const [min,sec]=text.split(' / ')[0].split(':').map(Number);
            metrics[tag]={display:text,actual:first.Position/1e6,error:Math.abs(min*60+sec-first.Position/1e6)};
            save('position',metrics);
        };
        await shot('music-playing');
        await pause(1400);
        sample('playing');
        await click('Forward');
        await until(()=>first.calls.includes(10000000),'forward call');
        await pause(160);
        sample('seek');
        first.CanGoNext=false;
        first.send('CanGoNext','b');
        await pause(340);
        sample('afterCapabilityChanged');
        check(!widget.buttons.get('Next').reactive,'unsupported command disabled');
        await click('Next');
        check(!first.calls.includes('Next'),'disabled action not sent');
        first.CanGoNext=true;
        first.send('CanGoNext','b');
        await pause(230);
        await click('PlayPause');
        await until(()=>!widget.playing,'pause via button');
        await pause(330);
        sample('pause');
        await shot('music-paused');
        await click('Rewind');
        await pause(210);
        sample('rewind');
        await click('Next');
        await click('Previous');
        check(first.calls.includes('Previous')&&first.calls.includes('Next')&&first.calls.includes(-10000000),'player controls');
        await click('PlayPause');
        await until(()=>widget.playing,'resume via button');
        await pause(410);
        sample('resumed');
        const other=new Player('River','Paused',81000000);
        others.push(other);
        await until(()=>widget.pick.visible,'second player');
        await pause(170);
        await io.click(widget.pick);
        await until(()=>widget.track.text==='River','pin second player');
        check(widget.time.text.includes('1:21'),'selected player position');
        await shot('music-pinned');
        other.destroy();
        await until(()=>widget.track.text==='Shore','unpin on exit');
        await pause(200);
        sample('fallback');
        first.destroy();
        await until(()=>!widget.current,'empty status on exit');
        check(!widget.time.visible&&!widget.buttons.get('Next').reactive,'no player state');
        await shot('music-empty');
        save('music',{calls:first.calls,measurements:metrics});
        for(const [name,m] of Object.entries(metrics))
            check(m.error<=1.15,'position tolerance '+name+' '+m.error.toFixed(2));
    } finally {
        io.close();
        first.destroy();
        others.forEach(x=>x.destroy());
        s.set_boolean('music-visible',false);
    }
}
