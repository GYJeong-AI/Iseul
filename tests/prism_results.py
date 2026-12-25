#!/usr/bin/env python3
"""Release evidence for the two known 1.0.0 builds. No session output trees,
local profile contents, browser HTML, environment variables or full logs."""
import csv, json, re, sys
from prism_audit import base, evidence, out, put, read, sha
from prism_visual import initial, pair
from compare_release import export

def unit(v, target):
    d=evidence/'prism-project'/('checks-'+v)
    assert (d/'manifest.log').read_text().split()[0]==target
    cases=[]
    for file in sorted(d.glob('*.log')):
        label=file.stem
        text=file.read_text()
        if label=='manifest':continue
        if label=='pixels':
            for group,s in json.loads(text).items():
                assert s['channels_different']==0
                cases.append(dict(suite='pixels/'+group,checks=s['pixels'],unit='pixels',status='PASS'))
            continue
        if label=='library_test':
            info=json.loads(text)
            assert all(info.values())
            count=len(info)
        elif label=='layout_test':
            assert '0 differences.' in text
            count=int(text.split()[0])
        elif label=='node':
            # Some node --test runners summarize files rather than subtests.
            # Run each .test.mjs directly and add its TAP footer exactly once.
            totals=[int(n) for n in re.findall(r'^# tests (\d+)$',text,re.M)]
            passed=[int(n) for n in re.findall(r'^# pass (\d+)$',text,re.M)]
            assert passed==totals and len(passed)==len(list((base/'tests').glob('*.test.mjs')))
            assert all(passed) and text.count('# fail 0')==len(passed)
            count=sum(passed)
        elif label.endswith('_test'):
            assert text.strip().endswith('OK')
            count=int(re.search(r'Ran (\d+) tests?',text)[1])
        else:
            count=sum(int(x) for x in re.findall(r'test result: ok. (\d+) passed; 0 failed;',text))
        assert count>0, file
        cases.append(dict(suite=label,checks=count,unit='checks',status='PASS'))
    export(out/'units.csv',cases)

def studio_controls(v, target):
    control_rows=[]
    ordered=None
    for suffix,platform in (('', 'Ubuntu 26.04.1'),('-arch-eds','Arch Linux'),('-f45','Fedora 45')):
        folder=evidence/('prism-ui-'+v+suffix)
        env=read(folder/'environment.json')
        assert env['build_manifest']==target and read(folder/'run.json')['passed']
        gtk=read(folder/'gtk.json')
        assert len(gtk['visited_pages'])==15 and len(gtk['actions'])==225 and not gtk['errors']
        assert len(gtk['checks'])==266 and len(set(gtk['controls']))==153
        if ordered is None:ordered=gtk['controls']
        assert gtk['controls']==ordered
        control_to_page={}
        for i,label in enumerate(gtk['checks']):
            if label.startswith('navigation '):page=label.removeprefix('navigation ')
            if label.startswith('control changes '):
                key=label.removeprefix('control changes ')
                assert key not in control_to_page and key in ordered
                control_to_page[key]=page
        assert list(control_to_page)==ordered
        for order,key in enumerate(ordered):
            page=control_to_page[key]
            assert page in gtk['visited_pages']
            inputs=sum(1 for p,k,_ in gtk['actions'] if (p,k)==(page,key))
            assert inputs>0
            control_rows.append(dict(platform=platform,gnome=env['gnome'],run=folder.name,manifest=target[:10],
                order=order+1,page=page,control=key,actions_on_page=inputs,changed_draft='PASS'))
    export(out/'studio-controls.csv',control_rows)

def details(v, target, session):
    def store(filename,entries):
        objects={}
        for folder,keys in entries:
            root=evidence/folder
            env=read(root/'environment.json')
            assert env['build_manifest'] in (initial,target)
            assert read(root/'run.json')['passed'],root
            objects[folder]=dict(manifest=env['build_manifest'],**{k:read(root/(k+'.json')) for k in keys.split()})
        text=json.dumps(objects,ensure_ascii=False)
        assert all(k not in text for k in ('/home/','/tmp/','file:///','/run/user/')),filename
        put(filename,objects)
    def both(case,keys):
        return [(r.name,keys) for r in pair(case,v)]
    def current(key):
        return 'prism-'+key.replace('@',v)
    store('studio',[(current('ui-@'+tag),'gtk') for tag in ('','-arch-eds','-f45')])
    studio_controls(v,target)
    views=[]
    for suffix,policy in [('', 'always'), ('-cpu','never')]:
        name=current('report-view-@-reader-loaded'+suffix)
        assert session[name]['status']=='PASS' and session[name]['report_test']=='True'
        for size in [1260,380]:
            row=read(evidence/name/f'report-{size}.json')
            assert row['width']==row['scrollWidth']==size
            assert row['imgCount']==row['imagesLoaded']==46
            assert row['videos']==row['moviesChecked']==24 and row['options']==row['cuesChecked']==65
            assert row['selections']==100 and row['worstErrorMs']<2 and row['webview_renderer']==policy
            assert all(row[k] for k in 'pacing metrics memory cue seek prev next paused playing nav'.split())
            views.append(dict(run=name,width=size,webkit_acceleration=policy,screen_images=row['imagesLoaded'],
                movies=row['moviesChecked'],cue_pairs=row['cuesChecked'],max_seek_diff_ms=round(row['worstErrorMs'],6),
                charts=row['selections'],overflow=row['scrollWidth']-size,steps='PASS',result='PASS'))
    export(out/'report-view.csv',views)
    store('optics',both('prism','optical-transfer'))
    store('banner-frames',both('banner-scene','banner-checks banner-contrast')+[
        (current('banner-scene-@-'+z),'banner-checks') for z in ['125','200','dual-repeat']])
    store('handling',[(current(name),keys) for name,keys in [
        ('banner-stress-@','banner-stress'),('banner-stress-@-125','banner-stress'),
        ('banner-queue-@-repeat','queue'),('session-mode-@-repeat','restricted-mode'),
        ('task-lifecycle-@','menu-lifecycle'),('task-quick-@','rapid-task'),
        ('osd-stress-@','stress'),('osd-scene-@-serial','fades'),('surfaces-@','pixels'),
        ('firefox-@-d13','corners'),('firefox-@-d13-aurora','corners'),
        ('banner-client-@','notify'),('firefox-theme-@-d13','firefox-views'),
        ('firefox-theme-@-d13-120-click','esr-controls'),
        ('firefox-@-mixed','corners refresh'),('firefox-@-mixed-aurora','corners refresh'),
        ('firefox-theme-@-mixed-click','esr-controls'),
        ('blur-@-motion-span','subpixel'),('blur-v1-motion-span','subpixel'),
        ('deployment-@-native','identity'),('dual-view-@-repeat','dual')]])
    store('lifetime',[(current('retention-shell-'+t+'-long'),'owners soak') for t in ['v1','@']])
    store('tabs',[(current('tabs'+suffix+'-'+t+'-serial'),'motion tap-trace reverse-trace swipe-trace segment-trace')
                  for suffix in ('','-light') for t in ('v1','@')])
    contrast=[]
    for name in ['contrast','contrast-more','contrast-chrome']:
        folder=current(name+'-@')
        assert session[folder]['status']=='PASS'
        for row in read(evidence/folder/'legibility.json'):
            contrast.append(dict(run=folder,**{k:r for k,r in row.items() if k!='data'}))
    export(out/'contrast.csv',contrast)

def features(v,session):
    rows=[]
    classes=[
        ('설정 앱','두 선택바, 검색, 터미널 미리보기, 적용과 취소','studio-controls-@-serial'),
        ('설정 앱의 밝기','독립 미리보기, 시스템 모드와 고대비, 설정 취소와 커밋','palette-@-120'),
        ('설정 앱 이동','화면 이동과 반대 방향 재입력, 캡처와 화면 갱신','page-motion-@-serial'),
        ('언어·글자 크기','한국어·영어·일본어, 선택바와 글자 중심','alignment-@-*'),
        ('창 크기','홈과 세부 설정, 검색, 좁은 화면의 뒤로 가기와 사이드바','resize-@'),
        ('배치','미리보기에서 편집, 이동, 적용, 취소, 잠금과 외부 변경','arrange-@ fit-@'),
        ('검색과 열기','설정 찾기, 다른 페이지로 실행과 재진입','search-@ studio-@'),
        ('데이터','디스크 공간 변화, 네트워크, 재조회와 빈 목록','lists-@ data-@-solo data-@-offset feed-refresh-@'),
        ('배경과 음악','배경 미디어 재생, 플레이어 상태와 조작','media-@ music-@'),
        ('독','기존 독의 설정, 방향 변경과 아이콘 배치 복원','dock-settings-@ dock-rebase-@'),
        ('테마 전환','탭 클릭, 밀기, 방향 전환, 착지 반사광','tabs-@-serial tabs-light-@-serial'),
        ('빠른 설정','색상, 슬라이더, 키보드, 하위 메뉴, 달력','controls-@ controls-@-serial'),
        ('날짜 메뉴','선택한 날, 오늘, 여러 일정, 도시, 날씨, 스크롤','agenda-@'),
        ('시계','한글, 영문, 숫자, 위아래 정렬','clock-@ clock-@-125 clock-@-150 clock-@-175 clock-@-200'),
        ('시계 해제','열두 번 생성·해제 후 위치 보정 복원','clock-lifetime-@'),
        ('시각 품질','배경 사진, 격자, 줄무늬, 명도·색 분포','prism-@'),
        ('가독성','배경과 글자 분리 측정. 예외와 표본 부족은 contrast.csv 참고','contrast-@ contrast-more-@ contrast-chrome-@'),
        ('소리·밝기','회색 창, 브라우저, 영상, 겹친 창, 전체 화면','osd-scene-@-serial osd-apps-@-repeat'),
        ('알림 배너','기본 GNOME 알림, 창 배경, 크기, 투명도, 이동','banner-scene-@-serial-backed banner-scene-@-125 banner-scene-@-200'),
        ('알림 기록','시스템과 메뉴의 밝기 조합, 한 장과 여러 장, 키보드 포커스, 펼치기와 접기','message-ink-@-visible message-ink-@-visible-system-dark'),
        ('다른 앱의 알림','별도 프로세스에서 전송 및 갱신 후 동작 버튼 사용','banner-client-@'),
        ('알림 상호작용','대기열, 확장, 클릭, 숨김과 연속 요청, 닫은 뒤 기본 만료 처리','banner-queue-@-repeat banner-stress-@-settled banner-stress-@-125-settled'),
        ('팝업·확인창','접은 알림, 모의 전원 대화상자 및 메뉴 애니메이션 해제','surfaces-@'),
        ('할 일','메뉴, 완료, 복원, 삭제, 취소, 빠른 첫 클릭','task-menu-@-serial task-quick-@ task-lifecycle-@'),
        ('입력 중 데이터','입력 유지, 충돌, 대량 목록','planner-@'),
        ('입력·독','가상 마우스, 키보드, 터치, 포커스, 반복 클릭','inputs-@ touch-@ navigation-@ press-cache-@'),
        ('접근성','고대비, 큰 글자, 모션 설정 및 사용자 지정 색 대비 경고','access-@ ui-@ legibility-@'),
        ('화면 변경','가상 화면 배율 혼합, 회전, 분리, 재연결과 화면 선택','dual-view-@-repeat'),
        ('모니터 변경','Ubuntu Dock 사용과 미사용, 디스플레이 재배치. Shell 경고는 별도 기록','display-@-dock display-@-nodock'),
        ('보조 화면 복귀','보조 화면의 카드, 주 화면으로 임시 이동과 여섯 번 재연결, 독 양쪽 조건','display-@-replug display-@-replug-dock viewport-@'),
        ('두 화면','표시창과 알림의 위치 및 배경','osd-scene-@-dual banner-scene-@-dual-repeat'),
        ('잠금 전환','격리 Shell 안에서 사용자 모드와 잠금 모드 전환','session-mode-@-repeat'),
        ('터미널','GNOME Terminal·Ptyxis, 색과 모양, 실제 버튼, 프로필 복원','terminal-@ terminal-buttons-@-serial terminal-refresh-@'),
        ('다른 확장','Ubuntu Dock, Blur my Shell과의 상호작용','blur-@'),
        ('Firefox','Debian 13 소프트웨어 환경, 모서리 변화와 양성 대조','firefox-@-d13 firefox-@-d13-aurora'),
        ('Firefox 이동','GNOME 50.1의 120 Hz 가상 화면과 격리한 Debian 13 ESR, 기본·Aurora 테마와 창 버튼','firefox-@-mixed firefox-@-mixed-aurora firefox-theme-@-mixed-click'),
        ('창의 소수점 이동','Blur my Shell의 두 방식으로 상단바·알림·음량을 동시 추적, 변형 차단 및 복귀','blur-@-motion-span'),
        ('120 Hz 창 이동 반복','동적·정적 흐림에서 실제 창 내용과 위치를 확인하고 세 면을 동시에 24회 추적','blur-@-motion-series-1 blur-@-motion-series-2'),
        ('Firefox 설정','프로필 선택, 검토, 취소와 보호','firefox-settings-@'),
        ('Firefox 테마','실제 Firefox ESR 별도 프로필로 세 모드, 창 버튼 및 기존 외관 복원','firefox-theme-@-d13'),
        ('Firefox 포인터','120 Hz 가상 화면에서 ESR의 최소화·최대화·복원·닫기 실제 입력','firefox-theme-@-d13-120-click'),
        ('이전 GNOME의 알림','46부터 51까지 배포판별 알림 시간·내용·아이콘, 단일 및 여러 장','message-ink-@-u24-fix message-ink-@-u24-10 message-ink-@-d13 message-ink-@-u25-10 message-ink-@-u26-10 message-ink-@-f45 message-ink-@-arch-eds message-ink-@-visible'),
        ('X11','Debian 13 GNOME, Xvfb','x11-@-d13'),
        ('수명','OSD, 설정 탐색, 반복 활성화와 해제','osd-stress-@ retention-@ retention-@-all retention-@-extended retention-shell-@-long'),
        ('이전·전환','가상 사용자 데이터로 v41 이전, 확장 전환, 원복','migration-@ deployment-@-native'),
        ('Iseul','실제 런처, 이름, 아이콘, 고정, 이전 ID, 활성 창','deployment-@-native'),
        ('설정 이동과 저장','다른 프로세스에서 설정 가져오기와 내보내기, 복구와 재실행','io-@ transfer-@ startup-@'),
        ('화면 배치','위젯 이동, 이웃 위젯 위치 보존, 상단바 너비와 겹침 확인','geometry-@ geometry-@-small relocate-@'),
        ('고해상도 전환','3360×2100과 1920×1080, 100~200%, 혼합 배율, 회전과 재연결','display-@-wide display-@-wide-dock'),
        ('창과 유리','창 순서, 겹친 투명 창, 굴절과 흐림, 모서리와 입력 위치','scene-@ cover-@ optics-@ boundary-@ blur-pair-@'),
        ('글자 출력','100~200%에서 실시간 출력과 캐시 사용 조건 확인',
            ' '.join('precision-@-'+str(z) for z in (100,125,150,175,200))),
        ('배경 영상','화면 전체와 일부만 갱신, 대체 경로와 재생 속도','playback-@ video-cost-@ regions-@ upload-@ bands-@'),
        ('캐시 진단','배경, 카드와 미리보기 처리 경로를 별도로 실행','cache-activity-@ cache-sweep-@ card-cost-@ populated-@ preview-cost-@'),
        ('위젯과 독 동작','검색·적용·이동, 독의 숨김과 고정 전환','tour-@ motion-@ dock-jump-@'),
        ('상단바 정리','GNOME 46과 50.1에서 끄는 순간의 처리와 다음 그리기에서의 객체 제거','panel-detach-@-u24-r1 panel-detach-@-u24-40-extended panel-detach-@-native'),
        ('상단바 메모리','GNOME 46 반복 후 주기별 수집 확인, 47~51은 중간 수집도 검사',
            'panel-older-@-u24 panel-older-@-u24-repeat panel-older-@-u24-isolated '+
            ' '.join('panel-release-@-'+tag for tag in ('u24-10','d13','u25-10','native','u26-10','arch-eds','f45-eds'))),
        ('반복 시험','32회씩 6가지 구성으로 GC·객체 집계, 검사 자체가 보관하는 기록 분리',
            'heap-@ heap-dock-@ heap-panel-@ heap-widgets-@ heap-paper-@ heap-inside-@ retention-raw-@'),
        ('셸 메모리','96회 켜고 끄며 장치·라이브러리와 익명 메모리를 분리, 계측 자료를 회차별로 저장','retention-raw-@-mapped'),
        ('동작 녹화','120 Hz 가상 화면에서 선택바 누르기, 밀기, 반대 방향 입력, 키보드와 착지 반사광',
            'tabs-film-@ tabs-film-light-@'),
        ('120 Hz 셸','가상 120 Hz에서 동작 유무와 좌표 추적. 간격은 별도 성능표 참고','cadence-@-120-release cadence-@-120-light'),
        ('120 Hz 페이지 전환','15페이지, 세 배율, 이전 화면을 재사용할 때와 다시 그릴 때의 대조 실험','page-cost-@-capture-100 page-cost-@-capture-125 page-cost-@-capture-200'),
        ('120 Hz 설정','GTK 화면과 조작, 새 실행과 재실행, 전체 해상도 미리보기','studio-rate-@-120-reopen studio-rate-@-120-quality studio-rate-@-120-125 studio-rate-@-120-200'),
        ('120 Hz 재질','100·125·200%에서 굴절, 흐림, 색조, 투명도, 모서리 반경을 연속 변경',
            ' '.join('studio-rate-@-material-'+s+'-take'+r for s in ['100','125','200'] for r in ['1','2'])),
        ('가상 마우스 드래그','120 Hz에서 다섯 조절기 왕복, 손을 뗀 뒤 최종 값과 취소·저장 상태',
            ' '.join('studio-pointer-@-'+s+'-pointer' for s in ['100','125','200'])),
        ('미리보기 품질','세 배율에서 GTK 내 두 출력 경로의 화소 대조, 마우스 강조 범위, 대비와 메모리',
            ' '.join('studio-rate-@-material-'+s+'-measure' for s in ['100','125','200'])),
        ('120 Hz 보조 동작','터미널과 Ptyxis, 최소화와 최대화, 알림 기록, 툴팁, 독 메뉴 및 모의 확인창','terminal-rate-@-120 surface-rate-@-120'),
        ('120 Hz 탭','화면 밝기 연동 및 고정 모드, 반복·반대 방향 입력과 그리기','tabs-rate-@-120-release tabs-rate-light-@-120-release'),
        ('120 Hz 탭 반복','설정창 밝기를 테마에 연동할 때와 독립적으로 둘 때, 재입력부터 반사광 종료까지 60회와 별도 시간 추적',
            'tabs-rate-@-120-repeat-1 tabs-rate-light-@-120-repeat-1 tabs-rate-@-120-repeat-2 tabs-rate-light-@-120-repeat-2 tabs-rate-@-120-trace'),
        ('설정창 첫 전환','125% 120 Hz에서 사용자 캐시 초기 상태와 재방문을 Vulkan 및 GL로 구분',
            'page-pipeline-@-cold-vulkan page-pipeline-@-cold-gl'),
        ('120 Hz 측정','가상 화면의 동작과 자원 사용량, 입력 후 그리기 측정','prism-perf-@-120-1 prism-perf-@-120-2 performance-@-120-1 performance-@-120-2 latency-@-120-1 latency-@-120-2'),
        ('첫 메뉴·연속 음량','120 Hz에서 버튼 누름, 첫 가시 그리기, 내용 등장과 조절기 왕복을 분리해 관찰',
            ' '.join('first-menu-@-120-trace-'+str(n) for n in range(1,5))),
        ('첫 메뉴 준비 실험','실험용 포인터 감지 후 유리 바탕 생성과 실제 처음 누른 시점의 효과 비교',
            ' '.join('first-menu-@-120-'+action+'-'+str(n) for n,action in enumerate(
                'control prepare prepare control prepare control control prepare'.split(),1))),
        ('빠른 설정 필터 대조','2560×1080, 120 Hz에서 기본, 별도 시험용 필터, 흐림 제거 대조군 비교','popup-cost-@-wide-abccba'),
        ('알림 필터 비교','같은 격리 세션의 두 필터와 효과를 뺀 측정 대조군','banner-cost-@-abccba'),
        ('고주사율 와이드','2560×1080 가상 화면에서 120 Hz와 200 Hz로 독, 이동, 상호작용, 메뉴와 알림 관찰',
            ' '.join('cadence-@-wide-'+str(hz)+'-'+str(n) for hz in (120,200) for n in (1,2))),
        ('와이드 화면 반복','실행 순서를 반대로 바꾼 120 Hz와 같은 순서로 장치 클럭을 기록한 별도 시험',
            'cadence-@-wide-120-3 cadence-@-wide-120-4 cadence-@-wide-120-gpu-1 cadence-@-wide-120-gpu-2'),
        ('개별 부하','일곱 위젯별 확인, 모든 정보·메뉴와 영상, 별도 임시 터미널 테마',
            'populated-@-120-1 populated-@-120-2 populated-@-120-3 populated-@-120-4'),
        ('탭 렌더러 비교','Vulkan과 GL에서 선택, 연속 입력, 반사광 종료와 취소',
            'tabs-rate-@-120-driver-gl-1 tabs-rate-@-120-driver-gl-2 tabs-rate-@-120-driver-vulkan-1 tabs-rate-@-120-driver-vulkan-2'),
        ('화면 비교 문서','WebKit에서 380px와 1260px, 46개 화면, 100개 간격 차트, 24개 영상과 동작 65종, 프레임 이동. 웹 보기 가속 정책 두 가지','report-view-@-reader-loaded report-view-@-reader-loaded-cpu'),
        ('일반 성능','유휴, 배경 영상, 독과 창 이동 등','performance-@-1 performance-@-2'),
        ('팝업 성능','표시창, 알림, 창 크기, 드래그와 토글','prism-perf-@-1 prism-perf-@-2'),
        ('입력 지연','가상 입력에서 그려진 화면까지','latency-@-1 latency-@-2')]
    def guest_run(tag,c):
        # Replay on the same image with working calendar services.
        if tag=='arch':
            tag='arch-utc' if c=='controls' else 'arch-eds'
        if tag=='f45' and c!='osd-scene':
            tag='f45-eds'
        return f'{c}-@-{tag}'
    for os,tag in [('Ubuntu 24.04','u24'),('Ubuntu 24.10','u24-10'),('Debian 13','d13'),('Ubuntu 25.10','u25-10'),('Ubuntu 26.10','u26-10'),
                   ('Fedora 45','f45'),('Arch Linux','arch')]:
        classes.append((os,'가상 Wayland, 소프트웨어 렌더링. 설정, 메뉴, 할 일, 알림, 시계, 표시창',
                        ' '.join(guest_run(tag,c) for c in ('controls','studio-controls','task-menu','banner-scene','clock','osd-scene'))))
    for tag in ['f45','arch-eds']:
        classes.append(('추가 환경 '+('Fedora 45' if tag=='f45' else 'Arch Linux'),
                        '격리 사용자 공간의 설정 앱과 키보드 전환, 미디어',
                        ' '.join(f'{c}-@-{tag}' for c in ('ui','navigation','media'))))
    classes.append(('세계 시계 유무','Arch Linux에서 별도 시계 앱을 설치한 경우와 없는 경우에 세부 날짜, 일정과 날씨를 배치하고 끝까지 스크롤',
                    'agenda-@-arch-no-clocks agenda-@-arch-clocks'))
    for group,scope,keys in classes:
        names=[]
        for expr in keys.split():
            expr='prism-'+expr.replace('@',v)
            if expr.endswith('*'):
                with (out/'alignment.csv').open(encoding='utf-8-sig') as f:
                    names.extend(r['run'] for r in csv.DictReader(f) if r['run'].startswith(expr[:-1]))
            else:names.append(expr)
        assert names and all(session[n]['status']=='PASS' and session[n]['kind']=='수정 후' for n in names),group
        rows.append(dict(group=group,scope=scope,status='PASS',checks=sum(int(session[n]['checks']) for n in names),
                         runs=' '.join(names)))
    # A successful rerun is separate evidence. Include every early failure
    # and incomplete attempt in the handoff alongside the later observations.
    for name,record in session.items():
        if record['status']=='PASS' or record['kind']!='수정 후':continue
        group='초기 조건과 재현'
        if record['case']=='report_view':
            group='비교 문서 초기 검사'
            if name.endswith('-reader'):
                label='검사 스크립트의 수정 전후 값 선택 오류'
            elif name.endswith(('-pairs','-media')):
                label='격리된 WebKit에서 로컬 녹화 폴더를 읽지 못함'
            elif name.endswith(('-vfr','-portable')):
                label='여러 영상의 연속 탐색 중 페이지 응답 기한 초과'
            else:
                label='녹화본에서 연속으로 시점을 옮기다 재생기 오류'
        elif name.startswith('prism-panel-detach-'):
            label='40회 반복 후 기존 검사 시한 안의 JS 참조 회수'
        elif name.startswith('prism-panel-release-'):
            label='GNOME 46의 2번째 전환 직후 이전 JS 객체 회수'
        elif name.startswith('prism-data-'):
            label='다른 작업과 같은 디스크를 사용 중인 상태에서 용량이 50 MB 늘어나는지 확인'
        else:
            label=record['case']
        rows.append(dict(group=group,scope=label,status=record['status'],
                         checks=int(record['checks']),runs=name))
    from prism_deploy import summary
    deployments=summary(v)
    rows.append(dict(group='배포와 복구',scope='임시 홈 8종. 설치, 동일 버전 업데이트, 복원, 재업데이트와 제거, 예시 사용자 파일 보존',
        status='PASS',checks=sum(d['steps'] for d in deployments),runs=' '.join(d['name'] for d in deployments)))
    for group,reason in [
        ('실제 사용자 세션','수정본 설치, 실행 중인 확장 교체, 재로그인 및 실제 데이터 편집'),
        ('시스템 동작','실제 잠금·인증, 절전·복귀, 재시작·종료, 실제 알림 소리·키보드 음량·백라이트 변경'),
        ('브라우저','사용 중인 Snap Firefox의 실제 프로필 쓰기, Flatpak 실행, 모든 버전·부가 기능 조합'),
        ('하드웨어','물리 모니터 분리·연결, 고주사율과 광자 지연, 하이브리드 전환, AMD와 Intel 단독 GPU'),
        ('성능 한계','확장만의 전력·GPU 점유율, 물리 프레임 손실, 여러 날 연속 사용'),
        ('기타 환경','배포판별 실제 커널 부팅, GNOME 이외 데스크톱의 전체 UI, 모든 타사 알림·다른 확장 조합')]:
        rows.append(dict(group=group,scope=reason,status='NOT_RUN',checks=None,runs=None))
    export(out/'features.csv',rows)

def main(v):
    target=sha(base/('build/variants/prism-'+v)/'checksums.json')
    with (out/'sessions.csv').open(encoding='utf-8-sig') as f:
        session={r['name']:r for r in csv.DictReader(f)}
    unit(v,target)
    if '--units' in sys.argv:return
    details(v,target,session)
    if '--detail' not in sys.argv:features(v,session)

if __name__=='__main__':main(sys.argv[1])
