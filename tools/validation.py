#!/usr/bin/python3
"""Export bounded, path-free tables. Missing private lab evidence is never a pass."""
import csv
import json
from pathlib import Path
from statistics import mean

ROOT=Path(__file__).resolve().parents[1]
E=ROOT/"evidence"
DOC=ROOT/"docs"
DISTROS={"ubuntu24":"Ubuntu 24.04.5","ubuntu2410":"Ubuntu 24.10","debian13":"Debian 13",
         "ubuntu2510":"Ubuntu 25.10","ubuntu26":"Ubuntu 26.04.1","ubuntu2610":"Ubuntu 26.10",
         "arch":"Arch Linux","fedora45":"Fedora 45"}
SUITES={
    "all-options-a":"모든 설정 페이지·컨트롤 값 변경",
    "welcome-a":"기존 사용자 시작·이전",
    "arrange-a":"편집 초안·취소·키보드·적용",
    "slot-a":"위젯 자동 배치·이동·재배치",
    "sealed-navigation":"키보드 탐색",
    "dispatch-b-touch":"가상 터치 전달",
    "sealed-access":"접근성·글꼴·좁은 창",
    "sealed-planner":"할 일·저장·검색",
    "sealed-media":"동영상·사진·복귀",
    "bands-a":"영상 변경 영역·전체 프레임 대체",
    "focus-extents-a":"광학 효과 참조 대조",
    "release-package":"출시 패키지 설치·교체·복구·제거",
}
FOCUSED={
    "legacy-pages2":"원본 v41 설정 화면",
    "inputs-scoped":"실제 Clutter 가상 입력·아이콘·이동",
    "surfaces-scoped":"양 테마·밝기·메뉴·알림·전원 확인창",
    "display-03":"배율 혼합·세로·제거·재연결",
    "dualed-c":"설정창을 연 채 출력 재구성",
    "fit-a1":"작업 영역·배치 미리보기 일치",
    "dock-actual-a":"자동 숨김 포함 미리보기 독 클릭",
    "dock-rebase-15":"독 설정·방향·출력 재생성",
    "slide-15-144":"자동 숨김·나타남·144 Hz 가상 출력",
    "contrast-adaptive":"위젯 기본값 명암",
    "readable-chrome-c":"상단바·빠른 설정 기본값 명암",
    "quality-d-200":"200% 키·클릭·배경 갱신",
    "waitstyle-on-after":"v41 동시 설치 비활성 스타일 격리",
    "owners-released":"확장 반복 시작·종료·자원 회수",
    "music-02":"음악·플레이어 전환·시간",
    "data-isolated-c":"저장공간·날씨·주간 한도 모의 응답",
    "io-still-a":"파일 입출력·재사용·오프라인 오류",
    "terminal-03":"터미널 프로필·복구",
    "controls-01":"실제 터미널 창 조작",
    "x11-input-02":"Xvfb GNOME 48 XTest 입력",
    "x11-ui-03":"Xvfb GNOME 48 GTK 설정창",
    "alpha-01":"불투명 가림·반투명 예외",
    "transfer-02":"백업·복원·재실행",
    "tabs-02":"탭·반전 애니메이션",
    "motion-v41-02":"v41 줄무늬·독·창 이동",
    "motion-scene-01":"Next 줄무늬·독·창 이동",
    "firefox-v41-02":"v41 Firefox 재현 관찰",
    "firefox-02":"Next Firefox 흐림 유지",
    "resize-dual-b":"두 출력 창 크기 변경",
    "resize-single-b":"단일 출력 창 크기 변경",
    "release-studio":"최종 설정 화면·독립 인스턴스",
    "release-access":"최종 키보드·글꼴·배치 편집",
    "release-ui":"최종 설정 조작·초기화",
    "release-transfer":"최종 백업·복원",
    "release-migration":"최종 v41 이전",
    "release-deploy":"최종 GNOME 설치·업데이트",
    "release-media":"최종 미디어",
    "release-surfaces":"최종 메뉴·두 테마·전원 확인 창",
    "release-tour-clean":"최종 사용자 흐름 녹화",
    **{f"cache-still-{i}":"설정창 336회 이동·배치 편집 24회" for i in range(1,5)}
}

def data(path):
    return json.loads(path.read_bytes()) if path.is_file() else {}

def export(path,columns,items):
    with (DOC/path).open("w",encoding="utf-8-sig",newline="") as out:
        writer=csv.writer(out)
        writer.writerow(columns)
        writer.writerows(items)

def matrix():
    rows=[]
    def record(run,label,guest="",v=""):
        root=E/run
        info=data(root/"environment.json")
        result=data(root/"run.json")
        if not guest:
            guest="Debian 13" if run.startswith(("x11-","firefox-")) else "Ubuntu 26.04.1"
        version=info.get("gnome",info.get("test_version",v))
        profile="Xvfb" if info.get("x11") else "Wayland 가상 출력"
        if run.endswith("-release-package"):profile="격리된 홈"
        state="PASS" if result.get("passed") else "FAIL" if result else "NOT_RUN"
        if run=="firefox-v41-02" and state=="PASS":state="REPRODUCED"
        assert state in ("PASS","REPRODUCED"),(run,state,result.get("error"))
        digest=data(root/"install.json").get("current",{}).get("sha256","")
        rows.append([guest,version,profile,label,state,len(result["checks"]),run,
                     info.get("variant") or "",info.get("build_manifest") or digest])
    for guest,caption in DISTROS.items():
        version=data(E/(guest+"-all-options-a")/"environment.json")["gnome"]
        for suite,label in SUITES.items():record(guest+"-"+suite,label,caption,version)
    for run,label in FOCUSED.items():record(run,label)
    export("verification.csv",["환경","버전","격리 방식","검사","결과","주 실행기 검사 수","기록","단계","매니페스트 또는 패키지 지문"],rows)
    print("Verified records",len(rows))

def performance():
    rows=[]
    for name,title in [("matched-c-results","동일 장면"),("populated-01-results","개별·전체"),
                       ("abfilm-c-playback","영상"),("dense-c-playback","고밀도 영상")]:
        for v,series in data(E/(name+".json"))["average"].items():
            for scene,r in series.items():
                row=[title,name,v,scene]
                for key in ("cpu","shellCPU","pss","boardGpu","boardPower","shellMiB_p50","paint_p95",
                            "activeIntervals_p95","decodeFPS","stageContentHz","stageContentP95","toStageP95"):
                    row.append('' if r.get(key) is None else round(r[key],4))
                rows.append(row)
    export("performance.csv",["묶음","측정명","버전","장면","CPU %","Shell CPU %","PSS MiB","GPU 보드 %",
           "보드 W","Shell GPU 메모리 중앙값 MiB","paint p95 ms","활동 간격 p95 ms","디코더 fps","새 내용 Hz",
           "새 내용 간격 p95 ms","전달 p95 ms"],rows)
    visits=data(E/"cache-still-retention.json")
    assert len(visits)==4
    rows=[]
    for k in (0,1):
        runs=[visits[k],visits[3-k]]
        for r in runs:
            rows.append([r["run"],r["preset"],r["pages"],r["last"]["decoders"],r["last"]["pss"],
                         r["idle"]["pss"],r["cpuPerVisitMs"],r["handler"]["p95"],r["paint"]["p95"],
                         r["last"]["widgets"],r["last"]["fds"]])
        print(runs[0]["preset"],[round(mean(pair),3) for pair in zip(*(r[3:9] for r in rows[-2:]))])
    export("settings-memory.csv",["실행","단계","이동 횟수","파일 읽기","PSS MiB","대기 PSS MiB","CPU ms/이동",
        "핸들러 p95 ms","그리기 p95 ms","GTK 참조","FD"],rows)

if __name__=="__main__":
    performance()
    matrix()
