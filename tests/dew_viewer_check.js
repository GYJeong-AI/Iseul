// Runs only in a private lab copy. Never added to the published report.
(async()=>{
    const el=id=>document.getElementById(id);
    const assert=(ok,name)=>{if(!ok)throw Error(name);};
    const delay=ms=>new Promise(resolve=>setTimeout(resolve,ms));
    const wait=async(test,name)=>{
        for(let i=0;i<90;i++){if(test())return;await delay(95);}
        throw Error(name);
    };
    const visible=()=>document.documentElement.scrollWidth<=window.innerWidth;
    const checkpoint=name=>new Promise(resolve=>{
        document.title='Desktop Widgets · viewer '+name;
        const resume=e=>{
            if(e.code==='KeyJ'){
                e.preventDefault();window.removeEventListener('keydown',resume,true);resolve();
            }
        };
        window.addEventListener('keydown',resume,true);
    });
    const change=(id,value)=>{
        const node=el(id);
        node.value=value;
        node.dispatchEvent(new Event('change'));
        node.dispatchEvent(new Event('input'));
    };
    const media=Array.from(document.querySelectorAll('video'));
    try{
        assert(media.length===2&&el('action').options.length>12,'media');
        assert(document.querySelectorAll('#checks tbody tr').length===25,'first page');
        assert(visible(),'initial viewport overflow');
        await el('still').firstElementChild.decode();
        await checkpoint('ready');
        for(const key of ['snap','esr']){
            if(key==='esr')el('esr').click();
            await wait(()=>!el('start').disabled,'video unavailable '+key);
            await el('still').firstElementChild.decode();
            assert(el('still').firstElementChild.src.endsWith('chrome-'+key+'.png'),'comparison image');
            assert(media.every(v=>v.src.includes('/'+key+'-')),'clip switch');
            const fixes=Array.from(document.querySelectorAll('img[data-fix]'));
            await Promise.all(fixes.map(img=>img.decode()));
            assert(fixes.length===8&&fixes.every(img=>img.src.includes('/'+key+'-')&&img.naturalWidth===185),'test shots');
            if(key==='snap'){
                el('fixes').scrollIntoView();
                await checkpoint('fixes');
                const guide=el('profileguide');
                guide.querySelector('summary').click();
                guide.scrollIntoView();
                const shots=Array.from(guide.querySelectorAll('img'));
                // <details> contains lazy images. The first layout after opening
                // it initiates their load, and only then is decode() meaningful.
                await wait(()=>shots.every(img=>img.complete&&img.naturalWidth>0),'guide images');
                await Promise.all(shots.map(img=>img.decode()));
                assert(guide.open&&visible()&&shots.length===2&&shots.every(img=>img.naturalWidth===1440),'settings guide');
                guide.querySelector('summary').click();
            }
            el('motion').scrollIntoView();
            const runs=JSON.parse(el('data').textContent).runs[key];
            const steps=Array.from(el('action').options,o=>o.value);
            assert(steps.length===22,'all 22 events');
            for(const action of steps){
                change('action',action);
                const indices=runs.map(clip=>clip.frames.findIndex(sample=>sample[1]===action));
                await wait(()=>media.every((v,i)=>{
                    const list=runs[i].frames;
                    const n=indices[i];
                    const time=v.currentTime*1000;
                    const line=v.nextElementSibling.textContent;
                    return !v.seeking && v.readyState>=2 && time>=list[n][0]-.15 &&
                        time<(list[n+1]?.[0]??v.duration*1000) && parseInt(line)===n+1 &&
                        line.includes('전체 '+(list[n][3]/1000).toFixed(3)+' s');
                }),'seek first sample '+action);
            }
            change('rate','.5');
            change('action','switches');
            await wait(()=>media.every(v=>!v.seeking&&v.readyState>=2&&v.currentTime>1),'seek '+key);
            const starts=media.map(v=>v.currentTime);
            el('start').click();
            await wait(()=>media.every((v,i)=>v.currentTime>starts[i]+.23&&v.playbackRate===.5),'play '+key);
            el('stop').click();
            assert(visible()&&media.every(v=>v.paused),'pause or layout');
            const positions=()=>Array.from(document.querySelectorAll('.position'),node=>parseInt(node.textContent));
            await delay(180);
            const current=positions();
            for(const [id,delta] of [['frameNext',1],['frameBack',0]]){
                el(id).click();
                await wait(()=>media.every(v=>!v.seeking)&&positions().every((a,i)=>a===current[i]+delta),'frame '+id);
            }
            await checkpoint(key);
        }
        const area=el('resources');
        area.scrollIntoView();
        const panels=Array.from(area.querySelectorAll('details'));
        assert(panels.length===2,'memory panels');
        const charts=Array.from(area.querySelectorAll('svg.plot'));
        assert(charts.length===2 && charts[0].getBoundingClientRect().height>100,'chart layout');
        await checkpoint('resources');
        for(const panel of panels){
            panel.querySelector('summary').click();
            assert(panel.open && panel.querySelectorAll('tbody tr').length===25,'memory table');
            assert(visible(),'expanded layout');
        }
        for(const chart of charts){
            assert(chart.querySelectorAll('circle').length===75,'all chart points');
            assert(chart.querySelectorAll('polyline').length===3,'three memory curves');
            assert(chart.getBoundingClientRect().height>100,'expanded chart layout');
            assert(chart.getAttribute('aria-labelledby').split(' ').every(id=>chart.contains(el(id))),'graph label');
        }
        assert(new Set(Array.from(document.querySelectorAll('[id]'),n=>n.id)).size
                ===document.querySelectorAll('[id]').length,'duplicate id');
        el('matrix').scrollIntoView();
        el('next').click();assert(!el('prev').disabled,'next page');
        el('prev').click();assert(el('prev').disabled,'previous page');
        for(const status of ['FAIL','PASS','NOT_RUN']){
            change('state',status);
            const cells=Array.from(document.querySelectorAll('#checks tbody tr td:first-child'));
            assert(cells.length&&cells.every(c=>c.textContent===status),'filter '+status);
        }
        change('state','');change('area','GTK 설정');
        assert(document.querySelectorAll('#checks tbody tr').length===25,'area');
        change('area','');change('find','NOT_A_REAL_ISEUL_SEARCH_TERM');
        assert(!document.querySelector('#checks tbody tr'),'empty search');
        change('find','');change('state','FAIL');
        assert(visible(),'table overflow');
        await checkpoint('table');
        document.title='Desktop Widgets · viewer done';
    }catch(error){
        document.title='Desktop Widgets · viewer ERROR '+String(error).slice(0,100);
    }
})();
