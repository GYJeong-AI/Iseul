#!/usr/bin/env python3
"""Time-stamped viewing copies of real PipeWire frames. No tweening, scaling,
frame rate conversion or overlays on the recorded area. Input is VFR, RGB.
Verify the timestamps and frame count of the H.264 handoff against the MKV."""
import hashlib,json,subprocess,sys,tempfile
from pathlib import Path
from prism_visual import pair,load,base,evidence,initial
from prism_gallery import font,bold
from analyze_prism_motion import analyze

out=base/'docs/prism/recordings'
def encode(d,key,title):
    env=load(d,'environment')
    assert env['record'] and env['native_gl'] and not env['x11']
    if not (d/'frames.json').is_file():analyze(d)
    data=load(d,'frames')
    ledger=load(d,'frame-ledger')
    src=d/'stage.mkv'
    path=out/(key+'.mp4')
    data.update(manifest=env['build_manifest'],run=d.name,title=title,
                source_sha256=hashlib.sha256(src.read_bytes()).hexdigest(),file=path.name)
    stage='수정 전' if data['manifest']==initial else '수정 후'
    label=f"{title}   ·   {stage}   ·   1.0.0   ·   {data['manifest'][:10]}"
    refresh=(env['monitor']+'@60').split('@')[1]
    sub=f"{env['gnome']}    /    Wayland    /    격리 세션    /    RTX 3060    /    {data['width']} × {data['height']}    /    {refresh} Hz    /    100%"
    with tempfile.TemporaryDirectory() as tmp:
        parts=['pad=iw:ih+74:0:74:color=0x111923']
        for i,(line,face,pt,x,y,shade) in enumerate([(label,bold,22,'20',10,'0xf9fbff'),
                (sub,font,16,'20',45,'0xb6c6dd'),
                ('+%{pts:hms}    /    F%{n}',font,20,'w-text_w-24',25,'0x8ad6ff')]):
            stamp=Path(tmp)/f'line{i}.txt'
            stamp.write_text(line)
            spec=f'drawtext=fontfile={face}:textfile={stamp}:fontcolor={shade}:fontsize={pt}:x={x}:y={y}'
            parts.append(spec+(':expansion=none' if i<2 else ''))
        subprocess.run(['ffmpeg','-hide_banner','-v','error','-nostdin','-y','-threads','2','-filter_threads','2',
            '-i',str(src),'-an','-map_metadata','-1','-vf',','.join(parts),'-c:v','libx264','-threads','3',
            # Preserve the original VFR timestamps and straightforward seek
            # order. Long re-ordered groups stalled WebKit on backward jumps.
            '-pix_fmt','yuv420p','-crf','15','-preset','veryfast','-bf','0',
            '-force_key_frames','expr:if(isnan(prev_forced_t),1,gte(t,prev_forced_t+1.6))',
            '-fps_mode','passthrough','-enc_time_base','1:1000',
            '-video_track_timescale','16000','-movflags','+faststart',str(path)],check=True)
    probe=json.loads(subprocess.check_output(['ffprobe','-v','error','-select_streams','v:0',
        '-show_entries','stream=width,height:frame=pts_time,pkt_dts_time,key_frame','-of','json',str(path)]))
    assert probe['streams'][0]=={'width':data['width'],'height':data['height']+74}
    assert len(probe['frames'])==len(ledger)==data['exposures']
    keyframes=[]
    distance=0
    for f in probe['frames']:
        assert f['pts_time']==f['pkt_dts_time']
        ms=float(f['pts_time'])*1000
        if f['key_frame']:keyframes.append(ms)
        distance=max(distance,ms-keyframes[-1])
    assert keyframes[0]==0 and distance<1600.01
    data.update(max_seek_ms=round(distance,5),keyframes=len(keyframes))
    delta=max(abs(float(f['pts_time'])*1000-r['ptsMs']) for f,r in zip(probe['frames'],ledger))
    assert delta<.51,(d,delta)
    data.update(handoff_delta_max_ms=round(delta,6),sha256=hashlib.sha256(path.read_bytes()).hexdigest())
    (out/(key+'-frames.json')).write_text(json.dumps(dict(summary=data,frames=ledger),ensure_ascii=False,indent=1)+'\n')
    print(path.name,len(ledger),'frames',round(delta,5),'ms',flush=True)
    return data
def main(v,wanted):
    out.mkdir(exist_ok=True,parents=True)
    summaries=[]
    for case,title in [('task-menu','할 일 편집 · 완료 · 복원 · 삭제'),('banner-scene','알림과 움직이는 창'),
             ('osd-scene','볼륨 · 밝기와 움직이는 창'),('controls','빠른 설정과 날짜 메뉴'),
             ('studio-controls','설정 변경과 취소'),('page-motion','설정 화면 이동과 빠른 방향 전환'),
             ('tour','검색 · 적용 · 위젯 이동'),('motion','창 이동과 독의 숨김 · 표시'),
             ('tabs-film','선택바 · 누르기와 밀기 · 연속 선택'),('tabs-film-light','선택바 · 라이트 모드'),
             ('dock-jump','독 자동 숨김과 고정 반복'),('terminal-buttons','GNOME Terminal · Ptyxis')]:
        if wanted and case not in wanted:continue
        for i,d in enumerate(pair(case,v)):
            key=case+('-before' if i==0 else '-after')
            summaries.append(encode(d,key,title))
    index=out/'movies.json'
    if wanted and index.exists():
        keep=[row for row in json.loads(index.read_bytes()) if row['file'] not in {d['file'] for d in summaries}]
        summaries=keep+summaries
    index.write_text(json.dumps(summaries,ensure_ascii=False,indent=1)+'\n')
if __name__=='__main__':main(sys.argv[1],sys.argv[2:])
