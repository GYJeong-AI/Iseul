#!/usr/bin/env python3
"""Labelled test plates from original Shell pixels only, no reconstructions.
All titles and timing outside the captures. Verify each crop after writing.
python3 -B tests/prism_gallery.py VARIANT [case ...]"""
import hashlib,json,subprocess,sys,os
from pathlib import Path
from PIL import Image,ImageChops
from prism_visual import pair,load,base,evidence,pic,initial

out=base/'docs/prism/screens'
font='/usr/share/fonts/opentype/noto/NotoSansCJK-Medium.ttc'
bold='/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc'
def note(text,x,y,pt,rgb='#EDF3FC',strong=False):
    return ['-font',bold if strong else font,'-pointsize',str(pt),'-fill',rgb,'-annotate',f'+{x}+{y}',text.replace('%','%%')]

def render(case,title,basename,rows,roots,crop=None,zoom=1):
    def shot(index,tag,key,spec=None):
        d=roots[index]
        path=d/(tag+'.png')
        env=load(d,'environment')
        assert not env['x11']
        if case=='firefox-theme':
            assert env['libgl_always_software']=='1' and env['gnome']=='GNOME Shell 48.7'
        elif case=='message-46':
            assert env['libgl_always_software']=='1' and env['gnome']=='GNOME Shell 46.0'
        else:assert env['native_gl'] and env['gnome']=='GNOME Shell 50.1'
        time=load(d,'shot-times-ms')[tag]
        assert 0<=time[0]<=time[1]
        if not spec:spec=crop
        if not spec:
            with Image.open(path) as im:spec=(0,0,*im.size)
        x,y,w,h=spec
        return dict(label=key,source=path.name,run=d.name,manifest=env['build_manifest'],monitor=env['monitor'],
            scale=env.get('display_scale') or env['scale'],capture_ms=time,box=[x,y,w,h],
            gnome=env['gnome'],rendering='RTX 3060 + ESR SW' if env.get('browser_rootfs') else 'RTX 3060' if env['native_gl'] else ('Ubuntu 24.04' if case=='message-46' else 'Debian 13')+'  ·  소프트웨어',
            input_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),factor=zoom)
    table=[[shot(*cell) for cell in row] for row in rows]
    e=table[0][0]
    assert e['scale']==1
    monitor=e['monitor'].split('@')[0].replace('x',' × ')
    width=max(275,max(r['box'][2] for row in table for r in row)*zoom)
    n=len(table[0])
    assert all(len(row)==n for row in table)
    pad=16
    gap=14
    full=max(652,n*width+(n-1)*gap+pad*2)
    offset=(full-n*width-(n-1)*gap)//2
    height=72+sum(max(r['box'][3] for r in row)*zoom+74 for row in table)+4
    cmd=['magick','-size',f'{full}x{height}','xc:#111923','-gravity','NorthWest']
    cmd+=note(title,offset,13,20,'#FAFCFF',True)
    hz=(e['monitor']+'@60').split('@')[1]
    env=f"{e['gnome']}  ·  Wayland 격리  ·  {e['rendering']}  ·  {monitor}  ·  {hz} Hz  ·  100%  ·  "+('1:1' if zoom==1 else f'{zoom}배 픽셀 확대')
    cmd+=note(env,offset,42,13,'#B3C2D7')
    current=72
    for row in table:
        for i,r in enumerate(row):
            x,y,w,h=r['box']
            left=offset+i*(width+gap)
            t0,t1=r['capture_ms']
            fg='#88C9FF' if r['manifest']!=initial else '#E4EBF5'
            cmd+=note(r['label'],left,current+1,15,fg,True)
            cmd+=note('1.0.0  ·  '+r['manifest'][:10]+'  ·  +%.3f s'%(t0/1000),left,current+23,13,'#B9C6D8')
            dx=left+(width-w*zoom)//2
            dy=current+48
            src=evidence/r['run']/r['source']
            cmd+=['(',str(src),'-crop',f'{w}x{h}+{x}+{y}','+repage']
            if zoom!=1:cmd+=['-sample',f'{zoom*100}%']
            cmd+=[')','-geometry',f'+{dx}+{dy}','-composite']
            r['output_xy']=[dx,dy]
        current+=max(r['box'][3] for r in row)*zoom+74
    path=out/(basename+'.png')
    subprocess.run(cmd+['-strip','PNG24:'+str(path)],check=True)
    # Read-only pixel audit of the deterministic test report.
    with Image.open(path) as result:
        for row in table:
            for r in row:
                x,y,w,h=r['box']
                dx,dy=r['output_xy']
                ref=pic(evidence/r['run'],r['source'][:-4])
                assert x>=0 and y>=0 and x+w<=ref.width and y+h<=ref.height,(basename,w,h,ref.size)
                frag=result.crop((dx,dy,dx+w*zoom,dy+h*zoom))
                if zoom!=1:frag=frag.resize((w,h),Image.Resampling.NEAREST)
                assert ImageChops.difference(frag,ref.crop((x,y,x+w,y+h))).getbbox() is None,(basename,r)
    print(basename,full,height,flush=True)
    return dict(key=basename,case=case,title=title,size=[full,height],shots=table,
        sha256=hashlib.sha256(path.read_bytes()).hexdigest(),cropVerified=True)
def gallery(v,wanted):
    outputs=[]
    if not wanted or 'highlights' in wanted:
        roots=[]
        rows=[]
        for case,tag,label,box in [
            ('studio-controls','material-dark','테마와 밝기',(925,367,312,179)),
            ('controls','dark-rest','빠른 설정',(982,22,458,441)),
            ('task-menu','tasks','할 일',(344,35,316,232)),
            ('osd-scene','ocean','창 위의 볼륨 표시',(0,0,350,128))]:
            paths=pair(case,v)
            for p in paths:
                env=load(p,'environment')
                assert env['monitor']=='1440x900' and env['scale']==1 and not env['display_scale']
            i=len(roots)
            rows.append([(i,tag,label+'  ·  수정 전',box),(i+1,tag,label+'  ·  수정 후',box)])
            roots.extend(paths)
        outputs.append(render('highlights','Iseul   ·   화면과 조작 비교','highlights',rows,roots))
    def test(case,basename,title,rows,crop=None,zoom=1):
        if wanted and case not in wanted:return
        outputs.append(render(case,title,basename,rows,pair(case,v),crop,zoom))
    def ab(tag,extra='',box=None):
        a=(extra+'  ·  ') if extra else ''
        return [(0,tag,a+'수정 전',box),(1,tag,a+'수정 후',box)]
    def modes(*tags):
        return [ab(*q) for q in tags]
    def gestures(name,title,moments):
        if wanted and 'tabs' not in wanted:return
        roots=pair('tabs',v)
        rows=[[] for _ in moments]
        for i,root in enumerate(roots):
            meta=load(root,name+'-trace')
            reference=meta['input'][0]['time']
            def elapsed(row):
                return (row['before']+row['after'])/2-reference
            for row,(when,stage) in zip(rows,moments):
                frame=min(meta['rows'],key=lambda x:abs(elapsed(x)-when))
                label=('수정 전','수정 후')[i]+f'   ·   {stage}   ·   {elapsed(frame):+.0f} ms'
                row.append((i,frame['file'],label))
        outputs.append(render('tabs',title,'tab-'+name,rows,roots,zoom=2))
    gestures('tap','선택바  ·  누름부터 착지까지',[
        (-50,'입력 전'),(66,'누름'),(169,'이동'),(285,'반사광'),(700,'정지')])
    gestures('swipe','선택바  ·  드래그 중 유리 표현',[
        (-50,'입력 전'),(165,'이동 초반'),(285,'이동 중'),(415,'이동 후반'),(1070,'정지')])
    gestures('reverse','선택바  ·  연속 입력과 방향 변경',[
        (-50,'입력 전'),(108,'첫 선택'),(245,'두 번째 선택'),(390,'세 번째 선택'),(996,'종료')])
    test('task-menu','tasks','할 일 목록과 상단 메뉴',[ab('tasks')],(344,35,316,232))
    test('task-menu','task-actions','할 일 추가와 삭제 되돌리기',[
        [(1,'actions','메뉴 열기'),(1,'undo-menu','삭제 후 다시 연 메뉴')],
        [(1,'editing','항목 이름을 눌러 편집'),(1,'confirm','삭제 확인 단계')]],(344,35,412,347))
    test('task-menu','task-state','할 일  ·  삭제와 복원',[
        [(1,'removed','삭제 직후'),(1,'restored','실행 취소 후'),(1,'history','완료 기록')]],(344,35,316,232))
    test('task-menu','task-styles','할 일  ·  두 테마와 화면 밝기',[
        [(1,'classic-dark','Classic  ·  다크'),(1,'classic-light','Classic  ·  라이트')],
        [(1,'liquid-dark','Liquid Glass  ·  다크'),(1,'liquid-light','Liquid Glass  ·  라이트')]],(344,35,316,232))
    test('clock','clock','시계와 캡슐의 상하 여백',[ab('ko','한글'),ab('en','영문')],None,2)
    test('clock','clock-native','상단 날짜와 시간',[ab('ko'),ab('digits')])
    test('controls','quick','빠른 설정  ·  카드와 슬라이더',[ab('dark-rest')],(982,22,458,441))
    test('controls','quick-light','빠른 설정  ·  라이트',[ab('light-rest')],(982,22,458,441))
    test('controls','quick-change','볼륨과 밝기  ·  조작 중',modes(('dark-drag','누른 채 이동'),('dark-focus','키보드 초점'),
            ('dark-safe-level','안전 한도 아래'),('dark-overdrive','한도 초과')),(993,153,447,151))
    test('controls','submenu','하위 메뉴  ·  화면 오른쪽 끝',[ab('dark-submenu')],(974,20,466,643))
    test('controls','calendar','날짜와 일정  ·  내부 카드',[ab('dark-date')],(774,24,340,588))
    test('agenda','day','오늘과 다른 날짜를 선택한 상태',[ab('liquid-dark-event','다크'),ab('liquid-light-event','라이트')],(789,118,305,316))
    test('agenda','agenda','여러 일정과 세계 시계, 날씨',[
        [(1,'liquid-dark-event','첫 일정'),(1,'liquid-dark-forecast','아래로 스크롤'),(1,'liquid-light-forecast','라이트')]],(774,25,343,746))
    test('banner-scene','banners','알림 배너  ·  바로 아래 창의 색과 내용',modes(('light','흰 창'),('ocean','파란 창'),('browser','브라우저')),(431,21,580,169))
    test('banner-scene','banner-detail','알림 배너  ·  겹친 창과 움직이는 줄무늬',modes(('dark','어두운 창'),('moving','줄무늬'),('layers','반투명 창 중첩'),('light-mode','라이트')),(431,21,580,169))
    # Use the same 52px horizontal / 36px vertical surround for each native
    # 246x56 OSD. Disallow crops beyond the actual rendered stage.
    osd=(0,0,350,128)
    test('osd-scene','osd','볼륨과 밝기 표시창',modes(('dark','어두운 창'),('light','흰 창'),('ocean','파란 창'),('lemon','밝기 조절')),osd)
    test('osd-scene','osd-detail','표시창  ·  창의 위치와 겹침',modes(('moving','줄무늬'),('layers','반투명 창'),('fullscreen','전체 화면')),osd)
    test('studio-controls','alignment','테마와 밝기 선택바',modes(('material-dark','다크'),('material-light','라이트')),(925,367,312,179))
    test('studio-controls','studio','설정 첫 화면',[[(0,'home-dark','수정 전')],[(1,'home-dark','수정 후')]],(135,18,1170,810))
    test('studio-controls','settings','설정  ·  검색과 공통 외관',[
        ab('material-dark','왼쪽 위',(140,24,303,234)),ab('drag','조절 중',(890,617,364,200))])
    test('studio-controls','material','설정  ·  미리보기와 공통 설정',[
        [(1,'material-dark','다크')],[(1,'material-light','라이트')]],(135,18,1170,810))
    test('studio-controls','terminal-preview','터미널 설정과 미리보기',[
        [(1,'terminal-preview','앱 밝기와 분리된 터미널 외관')]],(135,18,1170,810))
    test('terminal-buttons','terminal','터미널 오른쪽 위 창 제어 버튼',
        modes(('gnome-terminal-liquid','GNOME Terminal'),('ptyxis-liquid','Ptyxis')),(831,171,235,74))
    test('terminal-buttons','terminal-input','터미널 버튼  ·  최대화와 닫기 입력',[
        [(1,app+'-liquid-'+phase,name+'  ·  '+desc) for phase,desc in (
            ('maximize-hover','올리기'),('maximize-down','누르기'),('close-hover','닫기에 올리기'))]
        for app,name in [('gnome-terminal','GNOME Terminal'),('ptyxis','Ptyxis')]],(831,171,235,74))
    test('prism','widget','위젯을 통과한 배경  ·  어두운 화면',[
        [(1,'scene-dark-30-raw','유리 없는 배경'),(0,'scene-dark-30-actual','수정 전'),(1,'scene-dark-30-actual','수정 후')],
        [(1,'scene-dark-30-raw','동일 위치'),(0,'scene-dark-30-pane','글자를 숨긴 상태  ·  전'),(1,'scene-dark-30-pane','글자를 숨긴 상태  ·  후')]],(1917,35,308,257))
    test('prism','widget-light','위젯을 통과한 배경  ·  밝은 화면',[
        [(1,'scene-light-30-raw','유리 없는 배경'),(0,'scene-light-30-actual','수정 전'),(1,'scene-light-30-actual','수정 후')]],(1917,35,308,257))
    test('prism','charts','동일 위치  ·  줄무늬와 촘촘한 격자',[
        [(1,name+'-dark-30-raw',title+'  ·  원본'),(0,name+'-dark-30-pane','수정 전'),(1,name+'-dark-30-pane','수정 후')]
        for name,title in [('stripes','줄무늬'),('fine-grid','격자')]])
    test('prism','widgets','달력 · 날씨 · 할 일 · 저장 공간 · 즐겨찾기',[
        [(0,'scene-dark-30-actual','수정 전'),(1,'scene-dark-30-actual','수정 후')]],(1850,25,710,704))
    test('prism','extras','음악과 네트워크',[ab('scene-dark-30-actual','음악',(148,178,497,185)),ab('scene-dark-30-actual','네트워크',(907,101,293,212))])
    test('message-ink','notification-header','시스템 라이트  ·  어두운 메뉴의 시간과 조작 버튼',
        modes(('liquid-dark-single','단일 알림',(342,38,442,150)),('liquid-dark-expanded','펼친 알림')),(342,38,442,392))
    test('message-dark','notification-light','시스템 다크  ·  밝은 메뉴의 시간과 조작 버튼',
        modes(('classic-light-list','묶음',(342,38,442,188)),('liquid-light-focus','키보드 포커스')),(342,38,442,392))
    test('banner-client','notification','다른 앱이 보낸 알림과 뒤쪽의 창',
        modes(('notify-blue','파란 창'),('notify-yellow','노란 창'),('notify-blue-again','다시 파란 창')),(431,21,580,193))
    test('palette','brightness','설정 앱  ·  데스크톱 밝기와 독립된 미리보기',[
        [(1,'preview-dark','다크 미리보기'),(1,'applied-dark','저장 후')],
        [(1,'preview-light','라이트 미리보기'),(1,'applied-light','저장 후')]],(462,368,775,312))
    test('palette','text-contrast','설정 앱  ·  작은 설명과 제목의 구분',[
        ab('applied-light','라이트',(462,368,775,312)),ab('applied-dark','다크',(462,368,775,312))])
    def current(case,name,title,rows,box,suffix=''):
        if wanted and case not in wanted:return
        d=evidence/('prism-'+case+'-'+v+suffix)
        assert load(d,'run')['passed'] and load(d,'environment')['build_manifest']!=initial
        outputs.append(render(case,title,name,rows,[d],box))
    current('surfaces','dialogs','GNOME 확인창  ·  실제 종료 동작을 차단한 모의 요청',[
        [(0,theme+'-'+mode+'-'+what,title+'  ·  '+label)
             for theme,mode,title in [('classic','light','클래식 라이트'),('liquid','dark','리퀴드 글래스 다크')]]
        for what,label in [('logout','로그아웃'),('restart','다시 시작'),('shutdown','종료')]],(464,292,512,316))
    current('deployment','identity','Iseul  ·  GNOME 설치 확인',[
        [(0,'iseul','격리 계정의 실행 중 아이콘')]],(375,806,690,94),'-native')
    current('firefox-settings','firefox-settings','Iseul  ·  Firefox 외관 설정',[
        [(0,'firefox-review','프로필과 모드 선택')],[(0,'firefox-consent','대상 확인')]],(135,18,1170,810))
    current('firefox-theme','firefox','Firefox ESR  ·  프로필 한 개에서 모드 전환과 복원',[
        [(0,tag,title)] for tag,title in [('original','기존 테마'),('opaque','불투명'),
              ('alpha','반투명'),('glass','유리'),('remove','기존 테마 복원')]],(183,91,1072,101),'-d13')
    current('firefox-theme','firefox-buttons','Firefox ESR  ·  창 버튼에 마우스를 올리고 눌렀을 때',
        [[(0,'esr-'+tag+'-'+mode,label+'  ·  '+state,(x, y, 155, 55))
          for tag,label,x,y in [('minimize','최소화',1100,91),('maximize','최대화',1100,91),
                                ('restore','복원',1285,28),('close','닫기',1100,91)]]
         for mode,state in [('hover','가리킴'),('pressed','누름')]],None,'-d13-120-click')
    if not wanted or 'firefox-proxy' in wanted:
        p=evidence/('prism-firefox-'+v+'-mixed')
        assert load(p,'run')['passed'] and load(p,'environment')['browser_rootfs']
        probes=[('a-client','A   창 내용만'),('b-root','B   시험용 전체 복제'),
                ('c-root','B   전체 복제 유지'),('d-client','A   창 내용으로 복귀')]
        tags=[(0,load(p,key+'-trace')['rows'][0]['file'],label) for key,label in probes]
        outputs.append(render('firefox-proxy','Firefox ESR  ·  흐림과 창 복제 경로 비교','firefox-proxy',
                         [tags[:2],tags[2:]],[p]))
    if not wanted or 'subpixel' in wanted:
        from prism_subpixel import inspect
        roots=inspect(v)
        meta=load(roots[1],'subpixel')['rows'][2]
        x,y,w,h=meta['rect']
        bx,by,bw,bh=meta['banner']
        ox,oy,ow,oh=meta['osd']
        outputs.append(render('subpixel','Blur my Shell  ·  창이 0.5픽셀 움직일 때','subpixel',
            modes(('dynamic-0','상단바  +0 px',(x-2,0,w+2,h+24)),
                  ('dynamic-2','상단바  +0.5 px',(x-2,0,w+2,h+24)),
                  ('dynamic-4','상단바  +1 px',(x-2,0,w+2,h+24)),
                  ('dynamic-2','알림  +0.5 px',(bx-12,by-7,bw+24,bh+24)),
                  ('dynamic-2','음량  +0.5 px',(ox-28,oy-18,ow+56,oh+36))),roots))
    if not wanted or 'message-46' in wanted:
        from prism_legacy import verify
        roots=verify(v)
        outputs.append(render('message-46','Ubuntu 24.04  ·  사라졌던 알림 카드','notification-46',
            modes(('classic-light-single','단일 알림',(349,36,451,146)),('liquid-dark-list','알림 3개')),
            roots,(349,36,451,337)))
    file=out/'shots.json'
    if wanted and file.exists():
        keep=[q for q in json.loads(file.read_bytes()) if q['case'] not in wanted]
        outputs=keep+outputs
    file.write_text(json.dumps(outputs,ensure_ascii=False,indent=1)+'\n')
if __name__=='__main__':
    out.mkdir(exist_ok=True,parents=True)
    gallery(sys.argv[1],sys.argv[2:])
