// Offline validation package and its native controls. No existing browser.
import GLib from 'gi://GLib';
import {launch} from './studio.js';
import {devices,normal} from './devices.js';

export async function exercise(ctx){
    const io=devices(ctx);
    await io.move(215,704,335);
    await normal(ctx);
    const {check,until,shot,pause}=ctx;
    const script=GLib.getenv('DWN_SOURCE')+'/tests/report_view.py';
    try{
        for(const width of [1260,380]){
            const p=launch(ctx,['/usr/bin/python3','-B',script,String(width)],'report-'+width+'.log');
            let done=false;
            p.wait_async(null,(proc,res)=>{proc.wait_finish(res);done=true;});
            const ready=ctx.dir+'/result/report-'+width+'.json';
            await until(()=>done||GLib.file_test(ready,GLib.FileTest.IS_REGULAR),'offline evidence view',88000);
            if(!done){await pause(140);await shot('report-'+width);}
            await until(()=>done,'reader closed',5000);
            check(p.get_successful(),'report checked '+width);
            const test=JSON.parse(new TextDecoder().decode(GLib.file_get_contents(ready)[1]));
            check(test.width===width&&test.scrollWidth<=width+1,'no overflow '+width);
            check(test.imgCount===test.imagesLoaded&&test.imgCount>=30,'real media decoded '+width);
            check(test.nav&&test.details&&test.playing&&test.paused,'nav, disclosure, play and stop '+width);
            check(test.pacing&&test.selections===100,'all 25 motions on four outputs '+width);
            check(test.memory,'both memory plots and sample selector '+width);
            check(test.metrics,'both measurement tables, 27 rows each and 4 column groups '+width);
            check(test.cue&&test.pairs===12&&test.scrubs===24,'recorded input markers '+width);
            check(test.moviesChecked===24&&test.cuesChecked===65&&test.worstErrorMs<2,
                '24 recordings, 65 matched points at original resolution '+width);
            check(test.seek&&test.next&&test.prev,'VFR seek and step back and forth '+width);
        }
    }finally{io.close();}
}
