"""Load the shipped, local comparison in a temporary WebKitGTK session."""
import json, os, sys, traceback
from pathlib import Path
import gi
gi.require_version('Gtk','4.0')
gi.require_version('WebKit','6.0')
from gi.repository import Gtk, WebKit, Gio, GLib

lab=Path(os.environ['DWN_LAB'])
assert lab/'user'==Path.home() and lab/'runtime'==Path(os.environ['XDG_RUNTIME_DIR'])
width=int(sys.argv[1])
assert width in (380,1260)
root=Path(os.environ['DWN_SOURCE'])/'docs'/'prism'
doc=root/'index.html'
assert doc.is_file() and doc.resolve().parent==root
result=lab/'result'/f'report-{width}.json'
app=Gtk.Application(application_id='org.example.IseulReportCheck',flags=Gio.ApplicationFlags.NON_UNIQUE)
passed=False

start=r"""(()=>{
 const links=[...document.querySelectorAll('nav a')];
 const detail=document.querySelector('details');
 window.state={details:false,nav:false};
 const range=document.querySelector('.watch input');
 const charts=[...document.querySelectorAll('.memory [data-samples]')];
 state.memory=charts.length===2&&range.getBoundingClientRect().height>0&&[0,8,26].every(i=>{
   range.value=i;
   range.dispatchEvent(new Event('input'));
   return charts.every(chart=>{
     const p=JSON.parse(chart.dataset.samples)[i];
     return range.getAttribute('aria-valuetext')===p[0]+'회'&&chart.querySelectorAll('polyline').length===4&&
       [...chart.querySelectorAll('b')].every((b,j)=>b.textContent===p[j+1].toFixed(2));
   });
 });
 const pacing=document.querySelector('.pacing');
 const preset=JSON.parse(pacing.dataset.intervals);
 const [display,action]=pacing.querySelectorAll('select');
 state.pacing=display.options.length===4&&action.options.length===25;
 state.selections=0;
 for(let index=0;index<4;index++){
   display.selectedIndex=index;
   display.dispatchEvent(new Event('change'));
   for(let k=0;k<25;k++){
     action.selectedIndex=k;
     action.dispatchEvent(new Event('change'));
     const columns=[...pacing.querySelectorAll('.pace-col')];
     state.pacing=state.pacing&&columns.length===2&&columns.every((e,i)=>{
       const source=preset[index][k][i];
       if(!source)return k>=23&&i===0&&e.textContent.includes('NOT_RUN');
       const bars=[...e.querySelectorAll('.pace-row')];
       return bars.length===3&&bars.every((b,j)=>b.lastChild.textContent===source[j].toFixed(2)+' ms'
          &&b.querySelector('.pace-track b').getBoundingClientRect().width>0)
          &&e.querySelector('footer').textContent.includes(source[3]+' / '+source[4]);
     });
     state.selections++;
   }
 }
 display.selectedIndex=0;
 action.selectedIndex=0;
 action.dispatchEvent(new Event('change'));
 const metrics=[...document.querySelectorAll('.metrics')];
 state.metrics=metrics.length===2&&metrics.every(e=>{
   const select=e.querySelector('select'), check=e.querySelector('input');
   const visible=()=>[...e.querySelectorAll('tbody tr')].filter(r=>r.getBoundingClientRect().height>0);
   if(!select.getBoundingClientRect().height||visible().length!==13)return false;
   check.click();
   if(visible().length!==27)return false;
   const result=[1,2,3,0].every(i=>{
     select.selectedIndex=i; select.dispatchEvent(new Event('change'));
     const cols=[...e.querySelectorAll('thead [data-view]')].filter(c=>c.getBoundingClientRect().width>0);
     if(cols.length!==(i===3?5:6)||cols.some(c=>Number(c.dataset.view)!==i))return false;
     const hints=[...e.querySelectorAll('p[data-view]')].filter(c=>c.getBoundingClientRect().height>0);
     return hints.length===1&&Number(hints[0].dataset.view)===i&&visible().every(r=>{
       const cells=[...r.querySelectorAll('td')].filter(c=>c.getBoundingClientRect().width>0);
       return cells.length===cols.length&&cells.every(c=>c.textContent==='—'||c.textContent.includes(' → '));
     });
   });
   check.click();
   return result&&visible().length===13;
 });
 if(detail){const a=detail.open;detail.querySelector('summary').click();state.details=detail.open!==a;}
 for(const img of document.images)img.loading='eager';
 for(const d of document.querySelectorAll('details'))d.open=true;
 links.at(-1).click();
 const pair=[...document.querySelectorAll('.clips')].find(e=>e.querySelectorAll('video').length===2);
 window.testPair=pair.parentElement;
 pair.scrollIntoView();
 testPair.querySelector('.video-tools button').click();
 return true;
})()"""
measure=r"""(()=>{
 const images=[...document.images];
 const vs=[...testPair.querySelectorAll('video')];
 const docs=document.documentElement;
 const last=document.querySelector('nav a:last-child');
 const nav=last.getAttribute('aria-current')==='location'&&location.hash===last.hash;
 const obj={width:innerWidth,scrollWidth:docs.scrollWidth,height:innerHeight,
   videos:document.querySelectorAll('video').length,playing:vs.every(v=>v.currentTime>0),
   failed:vs.some(v=>v.error!==null),errorText:testPair.querySelector('.video-feedback').textContent,
   imgCount:images.length,imagesLoaded:images.filter(i=>i.complete&&i.naturalWidth>0).length,
   details:state.details,nav,tables:document.querySelectorAll('table').length};
 const wait=()=>JSON.stringify({...obj,step:state.step,waiting:true,movies:state.moviesChecked,cues:state.cuesChecked});
 if(obj.imgCount!==obj.imagesLoaded||!obj.playing&&!state.step&&!obj.errorText)return wait();
 const sel=testPair.querySelector('.video-tools select');
 const steps=[...testPair.querySelectorAll('.steps')];
 const tools=[...document.querySelectorAll('.video-tools')];
 const stamp=()=>Number(steps[0].querySelector('input').value);
 const ready=()=>vs.every(v=>v.paused&&!v.seeking);
 if(obj.errorText||obj.failed)return JSON.stringify({...obj,unexpectedError:true,
   codecs:vs.map(v=>[v.error?.code,v.error?.message,v.networkState,v.readyState,
     v.currentSrc.split('/').at(-1),v.canPlayType('video/mp4; codecs="avc1.640028"'),
     v.canPlayType('video/webm; codecs="vp9"')])});
 if(!state.step){
   testPair.querySelectorAll('.video-tools button')[1].click();
   state.playing=obj.playing;
   state.paused=vs.every(v=>v.paused);
   state.point=JSON.parse(testPair.querySelector('.clips').dataset.cues)[1].time;
   sel.selectedIndex=1;
   sel.dispatchEvent(new Event('change'));
   state.step='cue';
   return wait();
 }
 if(!ready())return wait();
 const times=vs[0].dataset.stamps.split(',').map(Number);
 const synced=()=>Math.abs(times[stamp()]-vs[0].currentTime*1000)<2;
 if(state.step==='cue'){
   state.cue=vs.every((v,i)=>Math.abs(state.point[i]-v.currentTime*1000)<2);
   const range=steps[0].querySelector('input');
   range.value=12;
   range.dispatchEvent(new Event('input'));
   state.step='seek';
   return wait();
 }
 if(state.step==='seek'){
   state.seek=stamp()===12&&synced();
   steps[0].querySelectorAll('button')[1].click();
   state.step='next';
   return wait();
 }
 if(state.step==='next'){
   state.next=stamp()===13&&synced();
   steps[0].querySelector('button').click();
   state.step='prev';
   return wait();
 }
 if (state.step==='prev') {
   state.prev=stamp()===12&&synced();
   state.initialNavigation=nav;
   state.text=steps[0].querySelector('input').getAttribute('aria-valuetext');
   state.step='videoChecks';
   state.cuesChecked=0;
   state.moviesChecked=0;
   state.worstErrorMs=0;
   const exercise=async ()=>{
     for(const pair of document.querySelectorAll('.clips[data-cues]')){
       if(!pair.querySelector('video[src]'))continue;
       pair.scrollIntoView();
       const points=JSON.parse(pair.dataset.cues),box=pair.parentElement;
       const choice=box.querySelector('.video-tools select');
       const videos=[...pair.querySelectorAll('video')];
       const sliders=[...pair.querySelectorAll('.steps input')];
       for(let i=1;i<points.length;i++){
         const target=points[i].time;
         const events=videos.map(()=>[]);
         const log=e=>events[videos.indexOf(e.target)].push(e.type);
         const kinds=["loadedmetadata","loadeddata","seeked","seeking","canplay","stalled","waiting","error","suspend","pause"];
         for(const v of videos)for(const type of kinds)v.addEventListener(type,log);
         choice.selectedIndex=i;
         choice.dispatchEvent(new Event('change'));
         const start=performance.now();
         let offsets;
         for(;;){
           await new Promise(r=>setTimeout(r,42));
           offsets=videos.map((v,j)=>Math.abs(v.currentTime*1000-target[j]));
           const status=box.querySelector('.video-feedback').textContent;
           if(status||videos.some(v=>v.error)||performance.now()-start>6100)
             throw Error(videos[0].src.split('/').at(-1)+' '+i+': '+JSON.stringify({status,offsets,events,video:videos.map(v=>[v.paused,v.seeking,v.readyState,v.networkState,v.currentTime,v.duration,v.error?.code,v.error?.message])}));
           if(videos.every((v,j)=>v.paused&&!v.seeking&&v.readyState>=2&&offsets[j]<2))break;
         }
         for(const [j,v] of videos.entries()){
           const t=v.dataset.stamps.split(',').map(Number),n=Number(sliders[j].value);
           if(v.videoWidth!==1440||v.videoHeight!==974||Math.abs(v.clientHeight-v.clientWidth*974/1440)>1.2)
             throw Error('video format '+[v.videoWidth,v.videoHeight,v.clientWidth,v.clientHeight]);
           if(t[n]>target[j]+2||t[n+1]<target[j]-2)
             throw Error('time mismatch '+[i,n,t[n],target[j],v.currentTime*1000]);
         }
         for(const v of videos)for(const type of kinds)v.removeEventListener(type,log);
         state.worstErrorMs=Math.max(...offsets,state.worstErrorMs);
         state.cuesChecked++;
         await new Promise(r=>setTimeout(r,95));
       }
       state.moviesChecked+=videos.length;
       // Avoid keeping two dozen different pipelines allocated in the test.
       if(box!==testPair)for(const v of videos){v.removeAttribute('src');v.load();}
       await new Promise(r=>setTimeout(r,140));
     }
   };
   exercise().then(()=>{state.step='finished'}).catch(error=>{state.error=String(error);state.step='failed'});
   return wait();
 }
 if(state.step==='videoChecks')return wait();
 if(state.step==='failed')return JSON.stringify({...obj,...state,unexpectedError:true});
 state.pairs=tools.length;
 state.scrubs=document.querySelectorAll('.steps input[aria-label]').length;
 state.options=tools.reduce((n,e)=>n+e.querySelectorAll('option').length-1,0);
 for(const d of document.querySelectorAll('details'))d.open=false;
 document.querySelector('nav a').click();
 scrollTo(0,0);
 return JSON.stringify({...obj,...state,nav:state.initialNavigation});

})()"""

def activate(app):
    w=Gtk.ApplicationWindow(application=app,title='Iseul',decorated=False)
    w.set_default_size(width,780)
    context=WebKit.WebContext.new()
    context.add_path_to_sandbox(str(root/'recordings'),True)
    view=WebKit.WebView(web_context=context,network_session=WebKit.NetworkSession.new_ephemeral())
    if os.environ.get('DWN_DETAIL'):
        view.get_settings().set_hardware_acceleration_policy(WebKit.HardwareAccelerationPolicy.NEVER)
    w.set_child(view)
    begin=False
    def poll():
        view.evaluate_javascript(measure,-1,None,None,None,done,False)
        return False
    def stop():
        app.quit()
        return False
    def done(view,res,started):
        global passed
        try:
            val=view.evaluate_javascript_finish(res)
            if started:
                GLib.timeout_add(1400,poll)
                return
            row=json.loads(val.to_string())
            if row.get('waiting'):
                print(row,flush=True)
                GLib.timeout_add(850,poll)
                return
            assert not row.get('unexpectedError') and not row['errorText'] and not row['failed'],row
            assert row['details'] and row['nav'] and row['paused'] and row['tables']==3,row
            assert row['videos']==row['scrubs']==24 and row['imgCount']==row['imagesLoaded'],row
            assert row['pairs']==12 and row['options']==65 and row['text'].startswith('F12 '),row
            assert row['selections']==100 and row['pacing'],row
            assert row['moviesChecked']==24 and row['cuesChecked']==65 and row['worstErrorMs']<2,row
            assert all(row[k] for k in ('playing','cue','seek','next','prev','metrics','memory')),row
            assert row['width']==width and row['scrollWidth']<=width+1,row
            row['webview_renderer']=view.get_settings().get_hardware_acceleration_policy().value_nick
            result.write_text(json.dumps(row,ensure_ascii=False,indent=1)+'\n')
            passed=True
            GLib.timeout_add(1550,stop)
        except Exception:
            traceback.print_exc()
            app.quit()
    def loaded(view,event):
        nonlocal begin
        if not begin and event==WebKit.LoadEvent.FINISHED:
            begin=True
            view.evaluate_javascript(start,-1,None,None,None,done,True)
    view.connect('load-changed',loaded)
    w.present()
    view.load_uri(doc.as_uri())
    GLib.timeout_add(78000,stop)

app.connect('activate',activate)
app.run([sys.argv[0]])
if not passed:sys.exit(1)
