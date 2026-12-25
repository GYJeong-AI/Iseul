#!/usr/bin/env python3
"""Offline report. Build only from checked screen crops and recorded stage videos."""
from pathlib import Path
from html import escape
import json, hashlib, csv, re
from collections import defaultdict
from urllib.parse import unquote

DOCS=Path(__file__).resolve().parents[1]/"docs"/"prism"
def read(name):
    return json.loads((DOCS/name).read_bytes())
def digest(name):
    return hashlib.sha256((DOCS/name).read_bytes()).hexdigest()

groups=[
('summary','전후 비교','왼쪽은 기존 Desktop Widgets Next, 오른쪽은 Iseul입니다. 원본 화면을 같은 크기로 잘라서 비교했습니다. 이미지를 누르면 원본 크기로 열립니다.',['highlights'],[]),
('notify','알림과 소리','알림과 표시창 뒤에 여러 창을 겹친 뒤 가장 위에 보이는 창을 바꿨습니다. 영상에서는 줄무늬 창이 움직입니다.',['banners','osd','notification','notification-header','notification-light','notification-46','banner-detail','osd-detail'],['banner-scene','osd-scene']),
('todo','할 일','오른쪽 위의 … 메뉴에서 추가하거나 마지막 변경을 되돌립니다. 항목 이름을 누르면 편집과 삭제가 나타납니다.',['tasks','task-actions','task-state','task-styles'],['task-menu']),
('panel','빠른 설정과 달력','안쪽 카드의 강한 흰 선을 없앴습니다. 푸른 트랙 위의 손잡이, 길게 펼쳐지는 하위 메뉴와 날짜 선택을 비교할 수 있습니다.',['quick','quick-light','quick-change','submenu','calendar','day','agenda','dialogs'],['controls']),
('board','위젯','같은 영상을 한 프레임에서 멈추고 원본, 수정 전, 수정 후를 촬영했습니다. 글자와 배경은 따로 검사했습니다.',['widget','charts','widget-light','widgets','extras'],['tour']),
('app','설정 앱','선택바의 양 끝과 검색 위치를 정리했습니다. 앱 밝기와 바탕화면 밝기는 별도로 지정할 수 있습니다.',['alignment','brightness','text-contrast','settings','studio','material','terminal-preview','identity'],['studio-controls','page-motion']),
('motion','탭 동작','첫 입력을 0ms로 두고 가까운 시점의 실제 캡처를 나란히 놓았습니다. 각 표본에 표시한 시각은 캡처 시작과 종료의 중간값입니다.',['tab-tap','tab-swipe','tab-reverse'],['tabs-film','tabs-film-light']),
('firefox','Firefox','격리된 프로필에서 기존 Aurora 테마를 적용한 뒤 원래 상태로 복구했습니다. Debian 13의 Firefox ESR에서 버튼을 확인했습니다. 마지막 비교는 실제 창의 흐림을 켜 둔 채 임시 셸의 유리에 그릴 대상을 A, B, B, A 순서로 바꾼 결과입니다. B는 깜빡임의 원인을 확인할 때만 쓴 실험 조건입니다.',['firefox','firefox-buttons','firefox-settings','firefox-proxy'],[]),
('subpixel','창과 유리의 움직임','Blur my Shell의 흐림을 유지한 채 줄무늬 창을 조금씩 옮겼습니다. 상단바, 알림, 음량 표시가 같은 창을 따라갑니다. 120 Hz는 별도 GNOME 가상 화면에서 확인했습니다.',['subpixel'],['motion','dock-jump']),
('detail','시계와 터미널','한글 날짜의 상하 여백과 GNOME Terminal, Ptyxis의 실제 창 제어 버튼을 비교했습니다.',['clock','clock-native','terminal','terminal-input'],['terminal-buttons'])]

style="""
*{box-sizing:border-box}
:root{color-scheme:light dark;--fg:#122133;--sub:#475b6f;--accent:#065ca3;--ground:#f1f5f9;--paper:#fff;--line:#d7e1ed;--focus:#0797ef;--shade:#e2eefb;--ink:#164a75}
@media(prefers-color-scheme:dark){:root{--fg:#ebf3fc;--sub:#aac0d7;--accent:#89c8ff;--ground:#0d141e;--paper:#172230;--line:#2d4155;--shade:#173554;--ink:#cae8ff}}
body{margin:0;font:16px/1.68 system-ui,"Noto Sans CJK KR",sans-serif;color:var(--fg);background:var(--ground);word-break:keep-all;overflow-wrap:anywhere}
a{color:var(--accent);text-underline-offset:4px} a:hover{text-decoration-thickness:2px}
:focus-visible{outline:3px solid var(--focus);outline-offset:4px}
header{background:radial-gradient(ellipse at 100% 145%,#15576c 0,transparent 62%),linear-gradient(140deg,#0f1e32,#142c4e);color:#fff}
main,.wide{max-width:1216px;width:93%;margin:0 auto}
header .wide{padding:44px 0 36px}header p{color:#d8e7f9;max-width:760px}
.meta{font:600 .8rem/1.6 system-ui;letter-spacing:.04em;color:#9fceff}
.meta:before{content:"";display:inline-block;width:10px;height:10px;border-radius:50%;background:#449cea;box-shadow:14px 0 #57bb5b;margin-right:26px}
h1,h2,h3{line-height:1.28;letter-spacing:-.035em;margin:0 0 12px}
h1{font-size:clamp(2rem,4vw,3.1rem);margin:12px 0}h2{font-size:clamp(1.5rem,3vw,2rem)}h3{font-size:1.12rem}p{margin:6px 0 16px}
nav{background:var(--paper);border-bottom:1px solid var(--line);position:sticky;top:0;z-index:2}
nav .wide{display:flex;overflow-x:auto;gap:8px;padding:10px 4px}
nav a,.links a,button{display:inline-block;font:600 .92rem/1.4 system-ui;text-decoration:none;white-space:nowrap;padding:10px 13px;color:var(--fg);background:none;border:1px solid transparent;border-radius:11px}
nav a:hover,nav a[aria-current],button:hover,.links a:hover{color:var(--ink);background:var(--shade)}
.links a,button{border-color:var(--line);color:var(--accent);background:var(--paper);cursor:pointer;margin:4px 4px 4px 0}
section{scroll-margin-top:82px;margin:44px 0}
section>p,figcaption,.fine,.notes{color:var(--sub)}
.card,details{background:var(--paper);border:1px solid var(--line);border-radius:18px;padding:clamp(12px,2.6vw,28px);margin:15px 0}
figure{margin:0;text-align:center}figcaption{padding:10px 3px 0;font-size:.88rem}
img,video{display:block;max-width:100%;height:auto;margin:auto;border-radius:10px}
video{width:100%;aspect-ratio:1440/974;background:#101b2c}
.metric-tools:not([hidden]),.metric-tools label{display:flex;align-items:center;flex-wrap:wrap;gap:10px 16px}
.metric-tools label{gap:8px;min-height:42px;cursor:pointer;font-size:.94rem}
.metric-tools input{width:20px;height:20px;accent-color:var(--accent)}
.metrics[hidden],.metrics [hidden]{display:none!important}.metrics tbody tr:hover>*{background:var(--shade)}
.pacing .metric-tools label{min-width:0;max-width:100%}.pacing select{min-width:0}
.pace-results{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,360px),1fr));gap:22px;margin:18px 0 16px;font-variant-numeric:tabular-nums}
.pace-col{background:var(--ground);padding:15px 18px;border-radius:15px;--tone:#8498ae}
.pace-col:last-child{--tone:#449cea}.pace-col h4{margin:0 0 9px}
.pace-col footer{margin:14px 0 0;padding:10px 0 0;font-size:.9rem;color:var(--sub)}
.pace-row{display:grid;grid-template-columns:3.5em auto 5.3em;gap:9px;align-items:center;font-size:.9rem;margin:10px 0;min-height:23px}
.pace-row span:first-child{color:var(--sub)}.pace-row span:last-child{text-align:right;font-weight:600}
.pace-track{display:block;height:10px;background:var(--line);position:relative;border-radius:7px}
.pace-track b{height:100%;display:block;background:var(--tone);border-radius:7px}
.pace-track:after{display:block;content:"";position:absolute;left:var(--guide);top:-4px;height:18px;border-left:2px solid var(--fg)}
@media(forced-colors:active){.pace-track b{background:Highlight;forced-color-adjust:none}}
.memory{--rss:#334966;--pss:#065ca3;--anon:#197043;--file:#9b4421}
@media(prefers-color-scheme:dark){.memory{--rss:#e4f0fd;--pss:#80bfff;--anon:#7fe1aa;--file:#ffb58a}}
.mem-plot{display:block;width:100%;font-size:16px;fill:var(--sub)}
.trace-0{color:var(--rss)}.trace-1{color:var(--pss)}.trace-2{color:var(--anon)}.trace-3{color:var(--file)}
.mem-values{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:2px 9px;font-variant-numeric:tabular-nums;text-align:left}
.mem-values span{display:flex;flex-wrap:wrap;justify-content:space-between;padding:4px 7px;border-bottom:1px solid var(--line)}
.watch:not([hidden]){display:flex;align-items:center;gap:10px;flex-wrap:wrap;margin:24px 0 12px}
.watch input{flex:1;min-width:90px;accent-color:var(--accent);height:32px}
.watch span{min-width:3.1em;font-variant-numeric:tabular-nums}
.video-tools{display:flex;flex-wrap:wrap;align-items:center;gap:6px 12px;margin-top:14px}
.video-tools label{display:flex;gap:9px;flex-wrap:wrap;align-items:center;max-width:100%;font-size:.9rem;color:var(--sub)}
.video-tools select,.metric-tools select{min-height:42px;max-width:100%;font:inherit;border:1px solid var(--line);color:var(--fg);background:var(--paper);border-radius:10px;padding:6px 12px}
.clips figure{min-width:0}
.steps{display:flex;align-items:center;justify-content:space-between;gap:8px;flex-wrap:wrap;padding-top:6px;color:var(--sub)}
.steps button{padding:9px 10px;font-size:.84rem;margin:0}
.steps button:disabled{opacity:.55;cursor:default}
.steps output{font-size:.86rem;font-variant-numeric:tabular-nums}
.steps input{width:100%;height:22px;accent-color:var(--accent);cursor:pointer;margin:4px 0 0}
@media(max-width:510px){.steps output{flex:1 0 100%;order:1}.steps button{flex:1}}
.video-feedback{margin:6px 0 0;font-size:.94rem}.video-feedback:empty{display:none}
@media(max-width:430px){.card button{max-width:100%;white-space:normal;overflow-wrap:anywhere}}
summary{cursor:pointer;font-weight:650}summary::marker{color:var(--accent)}
details[open]>summary{margin-bottom:18px}
.clips{display:grid;gap:14px;grid-template-columns:repeat(auto-fit,minmax(min(100%,400px),1fr))}
.scroll td small{display:block;color:var(--sub);font-size:.85rem;line-height:1.8}.fine{font-size:.9rem}.notes{font-size:.95rem;margin:16px 0}
table{width:100%;border-collapse:collapse;font-size:.92rem;font-variant-numeric:tabular-nums}th,td{white-space:nowrap;padding:9px 10px;text-align:right;border-bottom:1px solid var(--line)}th:first-child,td:first-child{text-align:left}th{color:var(--sub)}
.scroll{overflow-x:auto}.scroll th:first-child{position:sticky;left:-1px;background:var(--paper);color:var(--fg);box-shadow:1px 0 var(--line)}.scroll tr:last-child>*{border-bottom:0}
@media(max-width:720px){.scroll{padding:2px}.scroll th:first-child{max-width:116px;white-space:normal}}
footer{padding:24px 0 54px;border-top:1px solid var(--line)}
@media(max-width:620px){.wide,main{width:94%}header .wide{padding:28px 0}section{margin:30px 0}body{font-size:15px}.card,details{border-radius:14px}nav .wide{gap:1px}nav a{padding:9px}}
@media print{nav,video,button,.steps,.video-tools{display:none}details>*{display:block}section{break-inside:auto}.card{break-inside:avoid}header{color:#000;background:none}header p,.meta{color:#222}}
"""
script="""
for(const panel of document.querySelectorAll('.memory')){
 const watch=panel.querySelector('.watch'), range=watch.querySelector('input'), stamp=watch.querySelector('span');
 const charts=[...panel.querySelectorAll('[data-samples]')].map(chart=>({
   samples:JSON.parse(chart.dataset.samples),guide:chart.querySelector('.guide'),fields:chart.querySelectorAll('b')
 }));
 const update=()=>{
   const i=Number(range.value);
   const n=charts[0].samples[i][0], label=n+'회';
   range.setAttribute('aria-valuetext',label);stamp.textContent=label;
   for(const c of charts){
     c.guide.setAttribute('transform','translate('+(44+448*(n-1)/95)+')');
     c.fields.forEach((b,j)=>b.textContent=c.samples[i][j+1].toFixed(2));
   }
 };
 range.addEventListener('input',update);
 watch.hidden=false;update();
}
for(const panel of document.querySelectorAll('.pacing')){
 const data=JSON.parse(panel.dataset.intervals),[display,action]=panel.querySelectorAll('select');
 const results=panel.querySelector('.pace-results'),note=panel.querySelector('.pace-note');
 const make=(tag,label,style)=>{
   const el=document.createElement(tag);
   if(style)el.className=style;
   if(label)el.textContent=label;
   return el;
 };
 const paint=()=>{
   const screen=display.selectedIndex;
   const values=data[screen][action.selectedIndex],period=1000/(screen===3?200:120);
   const maximum=Math.ceil(Math.max(period*2,...values.filter(Boolean).map(x=>x[2])));
   const percent=x=>(100*x/maximum)+'%';
   results.style.setProperty('--guide',percent(period));
   const columns=values.map((v,i)=>{
     const col=make('div',null,'pace-col');
     col.append(make('h4',i?'수정 후':'수정 전'));
     if(!v){
       col.append(make('p','NOT_RUN · 예전 버전에는 통합 메뉴가 없습니다.','fine'));
       return col;
     }
     for(const [k,label] of ['중앙값','p95','p99'].entries()){
       const row=make('div',null,'pace-row'),bar=make('span',null,'pace-track'),fill=make('b');
       fill.style.width=percent(v[k]);
       bar.setAttribute('aria-hidden','true');
       bar.append(fill);
       row.append(make('span',label),bar,make('span',v[k].toFixed(2)+' ms'));
       col.append(row);
     }
     col.append(make('footer','긴 간격 '+v[3]+' / '+v[4]+'회 · '+(100*v[3]/v[4]).toFixed(2)+'%'));
     return col;
   });
   results.replaceChildren(...columns);
   note.textContent='세로선은 한 주기 '+period.toFixed(2)+'ms입니다. 두 막대의 눈금은 0~'+maximum+'ms입니다.';
 };
 for(const choice of [display,action])choice.addEventListener('change',paint);
 panel.hidden=false;paint();
}
for(const table of document.querySelectorAll('.metrics')){
 const tools=table.querySelector('.metric-tools'), sw=tools.querySelector('input'), sel=tools.querySelector('select');
 const change=()=>{
   for(const c of table.querySelectorAll('[data-view]'))c.hidden=c.dataset.view!==sel.value;
   for(const r of table.querySelectorAll('[data-extra]'))r.hidden=!sw.checked;
   table.querySelector('.scroll').scrollLeft=0;
 };
 sel.addEventListener('change',change);sw.addEventListener('change',change);
 change();tools.hidden=false;
}
let pausePair=null;
for(const pair of document.querySelectorAll('.clips')){
 const vs=Array.from(pair.querySelectorAll('video'));
 if(vs.length!==2) continue;
 const cues=JSON.parse(pair.dataset.cues);
 const make=(tag,label)=>{const el=document.createElement(tag);if(label)el.textContent=label;return el};
 const tools=make('div'), feedback=make('div');
 tools.className='video-tools';
 feedback.className='video-feedback';
 feedback.setAttribute('role','status');
 const caption=make('label','동작 선택');
 const select=make('select');
 for(const cue of cues)select.append(make('option',cue.label));
 caption.append(select);
 tools.append(caption);
 const add=(parent,text,fn)=>{
   const b=make('button',text);b.type='button';b.addEventListener('click',fn);parent.append(b);return b;
 };
 let session=0;
 const pause=()=>{session++;vs.forEach(v=>v.pause())};
 const selectPair=()=>{
   if(pausePair!==pause)pausePair?.();
   pausePair=pause;
 };
 for(const video of vs)video.addEventListener('play',selectPair);
 const fail=()=>{pause();feedback.textContent='영상을 열 수 없습니다. 위의 영상 열기 링크로 MP4를 확인해 주세요.'};
 const controls=vs.map((v,k)=>{
   const title=v.getAttribute('aria-label');
   const times=v.dataset.stamps.split(',').map(Number);
   const steps=make('div'), scrub=make('input'), stamp=make('output');
   steps.className='steps';
   steps.setAttribute('role','group');steps.setAttribute('aria-label',title+' 프레임 이동');
   scrub.type='range';scrub.min=0;scrub.max=times.length-1;scrub.step=1;
   scrub.setAttribute('aria-label',title+' 프레임');
   stamp.setAttribute('aria-live','off');
   steps.append(scrub);
   let current=0, pending=null;
   const clamp=n=>Math.max(0,Math.min(times.length-1,n));
   const frameAt=ms=>{
     let l=0,r=times.length;
     while(l<r){const m=(l+r)>>1;if(times[m]<=ms+.01)l=m+1;else r=m;}
     return clamp(l-1);
   };
   const display=n=>{
     current=clamp(n);
     scrub.value=current;
     const text='F'+current+' · '+(times[current]/1000).toFixed(3)+'초';
     stamp.textContent=text;scrub.setAttribute('aria-valuetext',text);
     prev.disabled=current===0;next.disabled=current===times.length-1;
   };
   const load=()=>{
     // Wait for a decoded frame, not just the track headers. Replacing
     // the pipeline during preroll can race a seek in embedded WebKit.
     if(v.readyState>=2&&!v.error)return Promise.resolve();
     if(!pending)pending=new Promise((resolve,reject)=>{
       const clear=()=>{pending=null;v.removeEventListener('loadeddata',ok);v.removeEventListener('error',bad)};
       const ok=()=>{clear();resolve()};
       const bad=()=>{clear();reject(new Error('media'))};
       v.addEventListener('loadeddata',ok);v.addEventListener('error',bad);
       v.preload='auto';
       if(v.error||v.networkState===0||v.networkState===3)v.load();
     });
     return pending;
   };
   const step=async n=>{
     selectPair();pause();feedback.textContent='';
     const ticket=session;
     const target=clamp(n);
     display(target);
     try{
       await load();
       if(ticket!==session)return;
       // Seek just inside the recorded exposure. No constant-fps assumptions.
       const ms=times[target], gap=(times[target+1]??(ms+2))-ms;
       v.currentTime=(ms+Math.min(.5,gap/2))/1000;
     }catch{if(ticket===session)fail()}
   };
   const prev=add(steps,'이전 프레임',()=>step(current-1));
   steps.append(stamp);
   const next=add(steps,'다음 프레임',()=>step(current+1));
   scrub.addEventListener('input',()=>step(Number(scrub.value)));
   const sync=()=>{
     if(!v.seeking&&v.readyState>=1)display(frameAt(v.currentTime*1000));
   };
   for(const name of ['seeked','pause','ended'])v.addEventListener(name,sync);
   if(v.requestVideoFrameCallback){
     let active=0;
     const follow=(_time,meta)=>{
       active=0;
       if(v.paused||v.ended)return;
       const frame=frameAt(meta.mediaTime*1000);
       if(!v.seeking&&frame!==current)display(frame);
       active=v.requestVideoFrameCallback(follow);
     };
     v.addEventListener('playing',()=>{if(!active)active=v.requestVideoFrameCallback(follow)});
   }else v.addEventListener('timeupdate',sync);
   display(0);
   v.after(steps);
   return {load,go:offset=>{v.currentTime=offset/1000;display(frameAt(offset))}};
 });
 const cue=async play=>{
   selectPair();pause();feedback.textContent='';
   const ticket=session, point=cues[select.selectedIndex].time;
   try{
     await Promise.all(controls.map(c=>c.load()));
     if(ticket!==session)return;
     controls.forEach((c,k)=>c.go(Math.max(0,point[k]-(play?200:0))));
     if(play)await Promise.all(vs.map(v=>{v.muted=true;return v.play()}));
   }catch{if(ticket===session)fail()}
 };
 select.addEventListener('change',()=>cue(false));
 add(tools,'함께 재생',()=>cue(true));
 add(tools,'둘 다 멈춤',pause);
 const help=make('p','동작을 고르면 두 영상이 해당 시점으로 이동합니다. 함께 재생은 동작 0.2초 전부터 시작합니다. F는 녹화된 프레임 번호입니다.');
 help.className='fine';
 pair.parentElement.append(tools,feedback,help);
}
const links=[...document.querySelectorAll('nav a')];
function selected(){for(const link of links){
 if(link.hash===(location.hash||'#summary')){
   link.setAttribute('aria-current','location');
   // Keep the current section in the horizontal tab strip on small screens.
   const r=link.getBoundingClientRect(),box=link.parentElement.getBoundingClientRect();
   if(r.left<box.left||r.right>box.right)link.parentElement.scrollLeft+=r.left-box.left-4;
 }
 else link.removeAttribute('aria-current');
}}
window.addEventListener('hashchange',selected);selected();
"""
def motion_panel(manifests):
    """Matched time distributions, with all recordings excluded."""
    from math import isfinite
    builds=sorted((key[:10] for key in manifests),key=lambda x:x!='33ebacf375')
    assert builds[0]=='33ebacf375' and len(builds)==2
    conditions=[
        ('120','2560 × 1080 · 120 Hz · 다크'),
        ('shell-dark','1440 × 900 · 120 Hz · 다크'),
        ('shell-light','1440 × 900 · 120 Hz · 라이트'),
        ('200','2560 × 1080 · 200 Hz · 다크')]
    actions=[
        ('quick-open','빠른 설정 열기'),('quick-close','빠른 설정 닫기'),
        ('submenu-open','Wi-Fi 펼치기'),('submenu-close','Wi-Fi 접기'),
        ('date-open','날짜 메뉴 열기'),('date-close','날짜 메뉴 닫기'),
        ('banner-in','알림 등장'),('banner-out','알림 퇴장'),
        ('slider','음량 드래그'),('osd-in','음량 표시창 등장'),
        ('osd-level','음량 변경'),('osd-out','음량 표시창 퇴장'),
        ('dock-icon-in','독 아이콘 진입'),('dock-icon-out','독 아이콘 이탈'),
        ('dock-in','독 열기'),('dock-out','독 숨기기'),('dock-reverse','독 방향 전환'),
        ('widget-in','위젯 진입'),('widget-press','위젯 누르기'),
        ('widget-release','위젯 놓기'),('widget-out','위젯 이탈'),
        ('drag','위젯 이동'),('reflow','배치 복원'),
        ('tasks-open','할 일 메뉴 열기'),('tasks-close','할 일 메뉴 닫기')]
    records=defaultdict(dict)
    for name in ['summary','wide']:
        with (DOCS/f'bench/120hz/{name}.csv').open(encoding='utf-8-sig') as f:
            for row in csv.DictReader(f):
                screen=row.get('component',row.get('hz'))
                if screen not in dict(conditions):continue
                series=records[screen,row['action']]
                ix=builds.index(row['manifest'])
                assert ix not in series
                suffix='_gap_ms' if name=='wide' else '_ms'
                times=[float(row[k+suffix]) for k in ('p50','p95','p99')]
                assert times==sorted(times) and all(isfinite(t) and t>0 for t in times)
                n=int(row['intervals'])
                late=int(row['long_gaps'] if name=='wide' else row['over12_5'])
                assert 0<=late<=n
                series[ix]=times+[late,n]
    values=[]
    for screen,_ in conditions:
        screen_rows=[]
        for code,_ in actions:
            entry=records[screen,code]
            assert set(entry)==({1} if code.startswith('tasks-') else {0,1}),(code,screen)
            screen_rows.append([entry.get(0),entry[1]])
        values.append(screen_rows)
    assert len(records)==len(actions)*len(conditions)
    def choices(options):
        return ''.join('<option>'+escape(title)+'</option>' for _,title in options)
    return ('<div class="card pacing" hidden data-intervals="'+json.dumps(values,separators=(',',':'))+'">'
         '<h3>동작별 프레임 간격</h3><p class="fine">메뉴를 열거나 창을 움직이는 동안 셸이 그리기를 마친 시점끼리 비교했습니다. 짧고 일정한 간격일수록 부드럽습니다.</p>'
         '<div class="metric-tools"><label>가상 화면<select>'+choices(conditions)+'</select></label>'
         '<label>동작<select>'+choices(actions)+'</select></label></div>'
         '<div class="pace-results" aria-live="polite" aria-atomic="true"></div>'
         '<p class="fine pace-note"></p><p class="fine">p95는 전체 간격 중 95%가 이 시간 이내였다는 뜻입니다. '
         '긴 간격은 한 주기의 1.5배를 넘은 횟수입니다. 실제 모니터의 프레임 손실은 측정하지 않았습니다.</p>'
         '<a href="bench/120hz/wide.csv">와이드 동작별 수치</a>　<a href="bench/120hz/summary.csv">1440 × 900 동작별 수치</a></div>')

def table(hz,manifests):
    root='bench/' if hz==60 else 'bench/120hz/'
    rows=defaultdict(list)
    with (DOCS/root/'performance.csv').open(encoding='utf-8-sig') as f:
        for line in csv.DictReader(f):rows[line['stage']].append(line)
    main=[('seven-idle','위젯 7개 유휴'),('classic-idle','클래식 유휴'),('banner-motion','알림 뒤 창 이동'),
          ('banner-dismissed','알림 종료 뒤'),('osd-moving','표시창 뒤 창 이동'),('after-dismissal','표시창 종료 뒤'),
          ('volume-drag','슬라이더 드래그'),('panel-quick','빠른 설정'),('panel-date','날짜 메뉴'),
          ('window-motion','일반 창 이동'),('dock-motion','독 자동 숨김'),('osd-movie','영상 위의 표시창'),('live-desktop','동영상 배경')]
    more=[('all-idle','기본 배치 유휴'),('wallpaper-only','배경화면만'),('widgets-only','위젯만'),
          ('chrome-idle','독과 상단바'),('window-still','정지한 창'),('window-resize','창 크기 변경'),
          ('osd-wall','배경 위 표시창'),('osd-app','앱 위 표시창'),('banner-still','정지한 알림'),('banner-cycle','알림 반복'),
          ('quick-toggle','빠른 설정 토글'),('browser','로컬 브라우저'),('osd-browser','브라우저 위 표시창'),('movie','재생 중인 영상')]
    assert set(rows)=={k for k,_ in main+more} and len(rows)==len(main+more)
    groups=[
        ('주요 지표','구간별 수치의 중앙값입니다. 그리기 시간은 셸의 한 화면 그리기 시작부터 종료까지입니다. 장치 GPU는 같은 장치를 쓰는 다른 작업도 포함합니다.',
         [('cpu','CPU %'),('paint_p95_ms','그리기 p95 ms'),('paint_p99_ms','그리기 p99 ms'),
          ('pss_MiB','PSS MiB'),('shell_vram_MiB','셸 VRAM MiB'),('device_gpu_pct','장치 GPU %')]),
        ('프레임 간격',f'연속된 두 그리기의 종료 시각 차이입니다. {1500/hz:g}ms를 넘은 비율은 중단 없는 이동 구간에서만 계산했습니다. 나머지 구간은 — 로 표시합니다. 대기 중 갱신이 없는 시간도 간격에 들어갑니다. 실제 모니터의 프레임 누락 수는 측정하지 않았습니다.',
         [('paints','그린 횟수'),('paint_avg_ms','그리기 평균 ms'),('interval_avg_ms','간격 평균 ms'),
          ('interval_p95_ms','간격 p95 ms'),('interval_p99_ms','간격 p99 ms'),('gap_pct',f'{1500/hz:g}ms 초과 %')]),
        ('CPU와 메모리','두 회차의 수치를 같은 비중으로 집계했습니다. CPU 합계에는 계산이 끝난 자식 프로세스가 포함됩니다. RSS는 공유 페이지를 중복 집계할 수 있습니다.',
         [('cpu','CPU %'),('shell_cpu','셸 %'),('engine_cpu','통계 %'),('decoder_cpu','디코더 %'),
          ('rss_MiB','RSS MiB'),('pss_MiB','PSS MiB')]),
        ('GPU와 전력','장치 사용량과 전력은 보드 전체를 나타냅니다. 셸의 표본 수가 적으면 한 작업의 수치로 해석하기 어렵습니다. 유효한 측정이 없으면 NOT_RUN을 표시합니다.',
         [('shell_gpu_pct','셸 GPU %'),('gpu_samples','셸 표본 수'),('shell_vram_MiB','셸 VRAM MiB'),
          ('device_gpu_pct','장치 GPU %'),('device_w','장치 전력 W')])]
    tools=(f'<h3>{hz} Hz · 1440 × 900</h3><div class="metrics"><div class="metric-tools" hidden>'
           f'<label>표시할 지표 <select aria-label="{hz} Hz 표시할 지표">'+
           ''.join(f'<option value="{i}">{label}</option>' for i,(label,_,_) in enumerate(groups))+
           f'</select></label><label><input type="checkbox" aria-controls="metrics-{hz}">모든 동작 보기 · {len(rows)}개</label></div>')
    out=[tools,f'<div class="card scroll" tabindex="0" role="region" aria-label="{hz} Hz 측정표 가로 스크롤">'
               f'<table id="metrics-{hz}" aria-label="{hz} Hz 성능 전후"><thead><tr><th scope="col">동작</th>']
    def per_view(tag,render):
        for i,(_,_,columns) in enumerate(groups):
            for field,title in columns:
                out.append('<'+tag+f' data-view="{i}"'+(' hidden' if i else '')+'>'+render(field,title)+'</'+tag.split()[0]+'>')
    per_view('th scope="col"',lambda key,title:title)
    out.append('</tr></thead><tbody>')
    for name,title in main+more:
        pair=sorted(rows[name],key=lambda r:not r['release'].endswith('33ebacf375'))
        assert {r['release'] for r in pair}=={'1.0.0-'+m[:10] for m in manifests}
        assert len(pair)==2 and all(int(r['n'])==2 and float(r['refresh_hz'])==hz for r in pair),name
        out.append(('<tr data-extra hidden>' if (name,title) in more else '<tr>')+'<th scope="row">'+title+'</th>')
        def format_pair(field,_):
            values=[r[field] for r in pair]
            if field=='gap_pct' and values==['NOT_RUN']*2:return '—'
            return ' → '.join(f"{float(value):.2f}" if value!='NOT_RUN' else value for value in values)
        per_view('td',format_pair)
        out.append('</tr>')
    out.append('</tbody></table></div><div aria-live="polite">')
    for i,(_,hint,_) in enumerate(groups):
        out.append(f'<p class="fine" data-view="{i}"'+(' hidden' if i else '')+'>'+hint+'</p>')
    out.append('</div></div><div class="links"><a href="'+root+'performance.csv">전체 측정표</a><a href="'+root+'runs.csv">회차별 측정</a><a href="'+root+'latency.csv">입력부터 그리기까지</a></div>')
    return ''.join(out)

def memory_graph(manifests):
    """Show shared-page accounting without comparing unrelated capture times."""
    sets=defaultdict(list)
    with (DOCS/'checks/memory-samples.csv').open(encoding='utf-8-sig') as stream:
        for r in csv.DictReader(stream):
            if r['streamed']=='True':sets[r['release']].append(r)
    assert set(sets)=={m[:10] for m in manifests}
    fields=[('rss_mib','상주 RSS',''),('pss_mib','비례 PSS','8 3'),
            ('pss_anon_mib','익명 PSS','2 3'),('pss_file_mib','파일 PSS','10 3 2 3')]
    x=lambda cycle:44+448*(cycle-1)/95
    y=lambda value:212-0.44*value
    out=['<h3>확장을 96회 껐다 켜는 동안의 메모리</h3>',
         '<p>각 회차에서 확장을 끈 직후, 시험 기록을 파일로 따로 저장한 두 실행입니다. 단위는 MiB입니다. 각 빌드의 표본을 이어 그렸습니다. 같은 회차라도 동시에 실행한 실험은 아닙니다.</p>',
         '<div class="card memory"><div class="clips mem-plots">']
    for n,key in enumerate(sorted(sets,key=lambda s:not s.startswith('33ebacf375'))):
        rows=sets[key]
        assert [int(a['cycle']) for a in rows]==[1,2,3,*range(4,97,4)] and all(int(a['weak'])==0 for a in rows)
        title=('수정 전' if not n else '수정 후')+' · '+key
        points=[[int(r['cycle']),*[round(float(r[f]),2) for f,_,_ in fields]] for r in rows]
        data=escape(json.dumps(points,separators=(',',':')),quote=True)
        out.append(f'<figure data-samples="{data}"><strong>{title}</strong>'
                   f'<svg class="mem-plot" role="img" aria-label="{title} 회차별 셸 메모리. 자세한 수치는 아래 표본 선택과 CSV 파일 참조" viewBox="0 0 515 247">')
        for a in (0,100,200,300,400):
            out.append(f'<path d="M44 {y(a)}h448" stroke="var(--line)"/><text x="35" y="{y(a)+5}" text-anchor="end">{a}</text>')
        for a in [1,24,48,72,96]:
            out.append(f'<text x="{x(a):.1f}" y="237" text-anchor="middle">{a}회</text>')
        for j,(field,_,dash) in enumerate(fields):
            series=[(x(int(a['cycle'])),y(float(a[field]))) for a in rows]
            assert all(0<t<=212 for _,t in series)
            path=' '.join(f'{u:.1f},{t:.1f}' for u,t in series)
            dash=(' stroke-dasharray="'+dash+'"') if dash else ''
            out.append(f'<polyline class="trace-{j}" points="{path}" stroke="currentColor" stroke-width="2.5" fill="none"{dash}/>')
        out.append('<path class="guide" d="M0 15V213" stroke="currentColor" stroke-width="1" transform="translate(492)"/></svg><figcaption class="mem-values">')
        for j,(field,label,dash) in enumerate(fields):
            out.append(f'<span class="trace-{j}">{label} <b>{points[-1][j+1]:.2f}</b></span>')
        out.append('</figcaption></figure>')
    out.extend(['</div><label class="watch" hidden>확장을 끈 회차 <input type="range" min="0" max="26" value="26" step="1"><span aria-hidden="true">96회</span></label>',
        '<p class="fine">RSS는 프로세스의 상주 메모리입니다. PSS는 공유 페이지를 나눠 계산합니다. 파일과 익명 PSS 외에 소량의 공유 메모리가 포함될 수 있습니다. 꺼진 뒤에 이전 위젯과 보조 프로세스는 남지 않았습니다.</p></div>',
        '<div class="links"><a href="checks/memory-samples.csv">표본별 메모리</a><a href="checks/memory-cycles.csv">모든 회차</a><a href="checks/memory.csv">실험별 표</a><a href="checks/navigation.csv">설정 페이지 이동</a></div>'])
    return ''.join(out)


def gestures(manifests):
    root='bench/120hz/'
    values=defaultdict(list)
    with (DOCS/root/'gestures.csv').open(encoding='utf-8-sig') as f:
        for row in csv.DictReader(f):
            assert int(row['samples'])==4 and row['manifest'] in {m[:10] for m in manifests}
            values[row['key'],int(row['scale'])].append(row)
    out=['<h3>설정창 · 120 Hz에서 유리 재질 조절</h3>',
        '<p>슬라이더를 움직이는 동안 새 미리보기가 그려진 간격입니다. 단위는 ms이고 짧을수록 더 자주 바뀝니다. 입력값은 정수 단위로 움직여 같은 값이 이어질 수 있습니다. 화면의 프레임 수와 다릅니다.</p>',
        '<div class="card scroll" tabindex="0" role="region" aria-label="미리보기 측정표 가로 스크롤"><table aria-label="미리보기가 변경된 간격의 중앙값"><thead><tr><th scope="col">조절 항목</th>']
    scales=[100,125,200]
    for scale in scales:out.append(f'<th scope="col">{scale}% · ms</th>')
    out.append('</tr></thead><tbody>')
    for key,title in [('glass-refraction','굴절'),('glass-blur','흐림'),('glass-tint','색조'),
                      ('transparency','투명도'),('glass-radius','모서리 반경')]:
        out.append('<tr><th scope="row">'+title+'</th>')
        for scale in scales:
            group=sorted(values[key,scale],key=lambda row:row['stage']!='v1')
            assert len(group)==2 and group[0]['stage']=='v1' and group[0]['manifest']!=group[1]['manifest']
            def pair(field):return ' → '.join(f"{float(r[field]):.2f}" for r in group)
            out.append('<td><strong>'+pair('preview_median_ms')+'</strong><small>p95　'+pair('preview_p95_ms')+
                       '</small><small>최장　'+pair('preview_max_ms')+'</small></td>')
        out.append('</tr>')
    out.append('</tbody></table></div><p class="fine">배율마다 한 빌드당 4회 측정했습니다. 굵은 숫자는 중앙값입니다. 중앙값과 p95는 회차별 통계의 중앙값, 최장은 네 회차 중 가장 긴 간격입니다. 시험은 GTK의 실제 조절기에 프로그램으로 값을 전달했습니다. 물리 입력 지연은 포함하지 않습니다.</p>')
    out.append('<div class="links">' + ''.join('<a href="'+root+file+'.csv">'+label+'</a>' for file,label in [
        ('gestures','전체 결과'),('gestures-runs','회차와 지연'),('gesture-worker','렌더링 계산'),
        ('pointer','가상 마우스 드래그'),('pointer-frames','드래그 그리기별 기록'),('gesture-render','출력 방식별 픽셀 차이'),('gesture-hover','마우스 강조 범위')])+'</div>')
    return ''.join(out)


def cue_options(key,clips):
    controls = {
        'task-menu': [('edit','편집'),('remove','삭제 선택'),('confirm','삭제 확인'),('complete','완료 처리'),('add','추가')],
        'banner-scene': [('open','알림 열기'),('move','창 이동'),('dismiss','알림 닫기')],
        'osd-scene': [('volume-open','음량 표시'),('move-start','창 이동'),('exit','사라지기'),('brightness','화면 밝기')],
        'controls': [('open','빠른 설정 열기'),('start','볼륨 드래그'),('toggle','스위치 전환'),('close','닫기'),('date-open','달력 열기')],
        'studio-controls': [('switch-off','끄기'),('switch-on','켜기'),('drag','슬라이더 누르기'),('release','놓기'),('segment','선택 변경'),('cancel','취소')],
        'page-motion': [('appearance','외관 열기'),('calendar','달력 열기'),('storage','저장공간 열기'),('home','홈으로 돌아가기'),('todo','할 일 열기')],
        'tour': [('open','설정 열기'),('theme-style/liquid','유리 테마 선택'),('search','검색'),('apply','적용'),('hold-calendar','길게 누르기'),('move-calendar','이동'),('drop-calendar','놓기')],
        'motion': [('window-move','창 이동'),('window-land','창 멈춤'),('dock-show','독 표시'),('dock-hide','독 숨김'),('dock-restore','독 복귀')],
        'tabs-film': [('tap / press dark','누르기'),('tap / release dark','놓기'),('swipe / begin','밀기'),('swipe / end','밀기 종료'),('reverse / down light','연속 입력'),('reverse / down dark','방향 변경'),('keyboard','키보드 입력')],
        'dock-jump': [('auto','자동 숨김'),('fixed','고정'),('rest','마지막 위치')],
        'terminal-buttons': [(app+'-liquid-'+part+'-release',name+' '+action)
            for app,name in [('gnome-terminal','GNOME'),('ptyxis','Ptyxis')]
            for part,action in [('maximize','최대화'),('maximize-full','복귀'),('minimize','최소화'),('close','닫기')]],
    }
    assert len(clips)==2 and clips[0]['file'].endswith('-before.mp4') and clips[1]['file'].endswith('-after.mp4')
    options=[{'label':'처음부터','time':[0,0]}]
    for name,label in controls['tabs-film' if key=='tabs-film-light' else key]:
        times=[next(e['ms'] for e in c['events'] if e['name']==name) for c in clips]
        assert all(0<=t<=c['durationMs'] for t,c in zip(times,clips))
        options.append(dict(label=label,time=times))
    return escape(json.dumps(options,separators=(',',':'),ensure_ascii=False),quote=True)


def frame_times(clip):
    record=read('recordings/'+clip['file'].removesuffix('.mp4')+'-frames.json')
    assert record['summary']==clip
    stamps=[f['ptsMs'] for f in record['frames']]
    assert len(stamps)==clip['exposures'] and stamps[0]==0 and all(a<b for a,b in zip(stamps,stamps[1:]))
    return ','.join(f'{t:g}' for t in stamps)


def build():
    images={r['key']:r for r in read('screens/shots.json')}
    videos=read('recordings/movies.json')
    clips=defaultdict(list)
    manifests=set()
    for r in videos:
        assert digest('recordings/'+r['file'])==r['sha256']
        clips[r['file'].rsplit('-',1)[0]].append(r)
        manifests.add(r['manifest'])
    assert set(images)=={v for *_,items,media in groups for v in items}
    assert set(clips)=={v for *_,media in groups for v in media}
    out=['<!doctype html><html lang="ko"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Iseul · 화면과 동작 비교</title><style>'+style+'</style><header><div class="wide"><div class="meta">Iseul　 /　 1.0.0</div><h1>변경 전후를 살펴보세요</h1>',
         f'<p>격리한 GNOME에서 앱과 확장을 직접 실행했습니다. 비교 이미지 {len(images)}장과 무음 영상 {len(videos)}개에서 실제로 그려진 화면을 확인할 수 있습니다. 현재 로그인한 사용자의 설치본은 유지했습니다.</p>',
         '<div class="meta">GNOME 50.1　 ·　 Wayland 가상 화면　 ·　 RTX 3060　 /　 Firefox ESR은 별도 소프트웨어 렌더링</div></div></header><nav aria-label="비교 항목"><div class="wide">']
    for target,title,*_ in groups+[('performance','성능'),('links','검증 자료')]:
        out.append(f'<a href="#{target}">{title}</a>')
    out.append('</div></nav><main>')
    for target,title,summary,items,media in groups:
        out.append(f'<section id="{target}"><h2>{title}</h2><p>{summary}</p>')
        for i,key in enumerate(items):
            img=images[key]
            path='screens/'+key+'.png'
            assert img['cropVerified'] and img['sha256']==digest(path)
            manifests.update(a["manifest"] for row in img["shots"] for a in row)
            w,h=img['size']
            label=escape(img['title'])
            featured=i==0 or (i==1 and target in ('notify','board','todo')) or key=='terminal'
            out.append(f'<div class="card"><h3>{label}</h3>' if featured else f'<details><summary>{label}</summary>')
            load='eager' if key=='highlights' else 'lazy'
            out.append(f'<figure><a href="{path}"><img width="{w}" height="{h}" loading="{load}" src="{path}" alt="{label} 비교 원본 열기"></a><figcaption><a href="{path}">원본 크기로 열기</a>　 {w} × {h}</figcaption></figure>')
            out.append('</div>' if featured else '</details>')
        for key in media:
            cues=cue_options(key,clips[key])
            out.append('<div class="card"><h3>영상 · '+escape(clips[key][0]['title'])+'</h3><div class="clips" data-cues="'+cues+'">')
            for c in clips[key]:
                path='recordings/'+c['file']
                node='수정 전' if 'before' in path else '수정 후'
                out.append(f'<figure><video data-stamps="{frame_times(c)}" aria-label="{escape(c["title"])} {node}" style="aspect-ratio:{c["width"]}/{c["height"]+74}" controls muted playsinline preload="none" src="{path}"></video><figcaption><a href="{path}">{node} 영상 열기</a>　{c["durationMs"]/1000:.1f}초 · {c["exposures"]}프레임</figcaption></figure>')
            out.append('</div></div>')
        out.append('</section>')
    assert len(manifests)==2,manifests
    out.extend(['<section id="performance"><h2>같은 조건의 성능</h2><p>수정 전 → 수정 후 순서입니다. 녹화를 끈 GNOME 가상 화면에서 측정했습니다. 한 논리 CPU가 100%입니다. 유휴 상태에서는 매 주사마다 화면을 그릴 필요가 없습니다.</p>',motion_panel(manifests),table(60,manifests),table(120,manifests),gestures(manifests),memory_graph(manifests),'<div class="links"><a href="performance.md">해석과 한계</a><a href="checks/runtime-files.csv">실행본의 파일별 변경</a><a href="bench/120hz/summary.csv">120 Hz 동작별 간격</a><a href="bench/120hz/populated-summary.csv">위젯별 사용량과 전체 구성</a><a href="bench/120hz/first-menu-summary.csv">첫 클릭과 메뉴 내용 표시</a><a href="bench/120hz/volume-repeat.csv">음량 왕복 조작</a><a href="bench/120hz/menu-filters/compare.csv">메뉴 필터 비교</a><a href="bench/120hz/selector-inputs.csv">탭과 입력</a><a href="bench/120hz/pointer.csv">슬라이더 드래그</a><a href="bench/120hz/renderers.csv">그래픽 출력 비교</a><a href="bench/120hz/page-method.csv">페이지 전환 방식</a><a href="bench/120hz/native-actions.csv">터미널·독 메뉴와 확인창</a></div></section>'])
    out.extend(['<section id="links"><h2>검증 자료</h2><div class="links"><a href="design.md">화면별 원인과 설계</a><a href="validation.md">검증 범위와 NOT_RUN</a><a href="checks/sessions.csv">환경별 실행 기록</a><a href="checks/features.csv">기능별 검증</a><a href="checks/studio-controls.csv">설정 153개 변경 확인</a><a href="checks/firefox-modes.csv">Firefox 외관과 복원</a><a href="checks/deployments.csv">배포판별 설치와 복원</a><a href="checks/deploy-steps.csv">업데이트 전후의 파일 해시</a><a href="checks/units.csv">자동 검사</a><a href="checks/notification-ink.csv">알림 시간과 아이콘의 대비</a><a href="checks/reference-colours.csv">참고 사진의 색</a><a href="checks/colour-coverage.csv">화면별 기준색</a><a href="checks/notification-guests.csv">GNOME 버전별 알림</a><a href="checks/notification-46.csv">GNOME 46의 알림 폭</a><a href="checks/subpixel.csv">소수점 이동</a><a href="checks/motion-repeat.csv">창 이동 48회</a><a href="bench/120hz/tab-repeat.csv">탭 반복 120회</a><a href="bench/120hz/tab-repeat-phases.csv">반사광과 밝기 전환</a><a href="bench/120hz/first-appearance-summary.csv">설정창 첫 전환</a><a href="checks/live-observation.json">실제 세션 관찰</a><a href="checks/dock-notifications.csv">Ubuntu Dock 알림 대조</a><a href="checks/subpixel-frames.csv">창 추적 프레임</a><a href="checks/firefox-corners.csv">Firefox 모서리 검사</a><a href="checks/firefox-route.csv">Firefox A-B-B-A</a><a href="checks/firefox-movement.csv">Firefox 이동</a><a href="reproduce.md">검사 재현</a><a href="../firefox-theme.md">Firefox 연동과 복원</a><a href="screens/shots.json">화면 좌표와 시간</a><a href="recordings/movies.json">영상 프레임 분석</a><a href="checks/frame-audit.csv">프레임별 검토 요약</a><a href="checks/report-view.csv">비교 페이지의 동작 확인</a><a href="../install.md">설치와 복구</a></div><p class="notes">영상은 같은 동작을 별도로 실행한 결과라서 입력 시각과 재생 길이가 조금씩 다릅니다. 함께 재생을 누르면 선택한 동작 직전부터 두 영상이 시작됩니다. 프레임 비교에는 영상 상단의 경과시간과 프레임 기록을 사용하세요. 녹화 영상의 초당 프레임 수로 성능을 판단하지 않았습니다.</p></section><footer class="fine">두 빌드 모두 1.0.0입니다. 파일 목록의 SHA-256 앞자리로 구분합니다.　'+' → '.join(m[:10] for m in sorted(manifests,key=lambda x:not x.startswith('33ebacf375')))+'</footer></main><script>'+script+'</script></html>'])
    observed={row['manifest'] for row in csv.DictReader((DOCS/'checks/sessions.csv').open(encoding='utf-8-sig'))
              if row['status']=='PASS' and row['stock']=='False'}
    assert len(observed)==2 and manifests==observed, (manifests,observed)
    dest=DOCS/'index.html'
    dest.write_text('\n'.join(out))
    print(dest,len(images),len(videos))
    return dest

def check(path):
    for rel in re.findall(r'(?:href|src)="([^"]+)"',path.read_text()):
        if rel.startswith('#'):
            assert f'id="{rel[1:]}"' in path.read_text()
            continue
        url=(path.parent/unquote(rel)).resolve()
        assert path.parent.parent.resolve() in url.parents and url.is_file(),url

if __name__=='__main__':
    check(build())
