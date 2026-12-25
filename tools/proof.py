#!/usr/bin/python3
"""Produce public coverage tables from schemas and actual isolated runs.

Only known keys, relative source paths, aggregate counters and fixture results
are exported. Raw profile values, session logs and historic text stay local.
"""
import argparse
import collections
import csv
import json
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

ROOT=Path(__file__).resolve().parents[1]
sys.dont_write_bytecode=True
sys.path.insert(0,str(ROOT/"studio"))
from catalog import COMPAT,PAGES
from language import Language
from workspace import INTERNAL

DOC=ROOT/"docs"
LAB=ROOT/"evidence"

def read(path):
    return json.loads(path.read_bytes())

def table(name,fields,rows):
    rows=list(rows)
    with (DOC/name).open("w",encoding="utf-8-sig",newline="") as stream:
        w=csv.writer(stream,lineterminator="\n")
        w.writerow(fields)
        for row in rows:
            assert len(row)==len(fields)
            w.writerow(["'"+v if isinstance(v,str) and v.lstrip().startswith(("=","+","-","@")) else v for v in row])
    print(name,len(rows))

def original(manifest):
    def join(xs):
        return " | ".join(xs)
    def code():
        for path,v in sorted(manifest["files"].items()):
            assert not path.startswith(("/","."+"/")) and ".." not in Path(path).parts
            yield [path, v.get("lines",""), v["bytes"],v["sha256"],
                   *(join(v.get(field,[])) for field in ("entrypoints","imports","controls","signals"))]
    table("source-index.csv",["v41 상대 경로","행","바이트","SHA-256","선언","가져오기","API·컨트롤","신호"],code())
    counts=collections.defaultdict(collections.Counter)
    for path,v in manifest["historicalEvidence"].items():
        # Files under rootfs can be dependency docs or logs. Count them in a
        # separate bucket. Never label keyword frequency as executed tests.
        category="/".join(path.split("/")[:2])
        kind="환경 자료" if "/rootfs/" in path else "결과·기록 후보"
        c=counts[(category,kind)]
        c["files"]+=1
        c["bytes"]+=v["bytes"]
        c.update(v["signals"])
    keys=("files","bytes","pass","passed","failed","NOT_RUN","critical","warning","skipped")
    table("historical-tests.csv",["v41 기록 묶음","분류",*keys],
          ([path,kind,*(c[k] for k in keys)] for (path,kind),c in sorted(counts.items())))

def settings(manifest,sessions):
    old=manifest["settings"]
    keys={}
    for xml in sorted((ROOT/"schemas").glob("*.xml")):
        for k in ET.parse(xml).iter("key"):
            name=k.attrib["name"]
            if name in keys:raise ValueError("Duplicate key "+name)
            keys[name]=k
    if missing:=old.keys()-keys.keys(): raise ValueError("Lost keys "+str(missing))
    actions=None
    controls=None
    for name in sessions:
        directory=LAB/name
        run=read(directory/"run.json")
        r=read(directory/"gtk.json")
        assert run["passed"] and not r["errors"] and set(r["visited_pages"])==set(PAGES)
        a={row[1] for row in r["actions"]}
        c=set(r["controls"])
        actions=a if actions is None else actions & a
        controls=c if controls is None else controls & c
    ui=Language("ko")
    owners={key:page for page,ks in PAGES.items() for key in ks}
    hidden={"window-width","window-height","maximized","last-page"}
    links={"linked-type","linked-appearance"}
    groups=[set(owners),hidden,links,set(INTERNAL),COMPAT]
    assert set(keys)==set().union(*groups) and sum(map(len,groups))==len(keys)
    paths={
        "positions":"이동·취소·원위치·잠금 / inputs, relocate, tour, display",
        "folders-locations":"중복 거부·순서·이름·목록 제거 / ui",
        "wallpaper-mode":"사진·영상·시스템 배경 / media, ui",
        "wallpaper-uri":"선택·실패·이전 값 유지 / ui, io, media",
        "wallpaper-fallback-uri":"잘못된 대체 파일 저장 거부 / ui",
        "wallpaper-framing":"표시 영역 설정·저장 전 확인 / ui, media",
        "weather-location":"수동 좌표·응답 모의 시험 / ui, io, data",
        "ui-language":"한국어·영어·일본어 전환 / ui",
        "terminal-theme-enabled":"동의·연동 동기화 / ui, terminal",
        "linked-type":"일괄 연결·일부 분리 / ui",
        "linked-appearance":"개별 재질 전환·기존 값 복귀 / ui, tour",
    }
    def rows():
        order=list(owners)+sorted(set(keys)-set(owners))
        for name in order:
            k=keys[name]
            prior=old.get(name)
            if prior and prior["type"]!=k.get("type"):raise ValueError("Changed type "+name)
            old_default=prior["default"] if prior else ""
            conversion="값과 형식 유지" if prior else "신규 기본값"
            status="조작"
            label=k.findtext("summary","")
            if name in owners or name in links:
                location=ui.name(owners.get(name,"appearance"))
                label=ui.title(name)
                if name in paths:
                    test=paths[name]
                elif name in controls:
                    test="GTK 컨트롤 조작·편집 값 변화 확인 / ui"
                elif name in actions and name.endswith("-visible"):
                    test="표시 스위치 양방향 동기화 / ui"
                else:raise ValueError("No coverage "+name)
                if name=="terminal-integration":conversion="연동 끔, 별도 동의"
                if name=="terminal-transparency":conversion="기존 다크 설정 이전 여부와 당시 밝기에 따라 선택"
                if name=="linked-appearance":conversion="재질이 공통값과 같은 요소만 연결"
                if name=="linked-type" and not prior:conversion="기존 개별 글꼴 유지"
            elif name in COMPAT:
                location="v41 호환"
                status="보존"
                test="별도 컨트롤 없음 / 형식 대조·가져오기"
                if name=="terminal-theme-mode":conversion="다크 고정"
                elif name=="terminal-light-transparency":conversion="값 유지, 이전 시에만 참조"
                elif name in {"dock-position","dock-icon-size"}:conversion="v41 값 보존, 실제 값은 독 설정 사용"
            elif name in INTERNAL:
                location="내부 상태"
                status="관리"
                test="이전·복원·프로필 복구 / migration, transfer, terminal"
                conversion="이전 대상 제외, 새 프로필에서 관리"
            else:
                assert name in hidden
                location="창 상태"
                status="자동"
                test="창 상태 이전·유지 / profile_test, ui"
                conversion="Next에서 먼저 저장한 값 우선"
            yield [location,label,name,k.get("type"),k.findtext("default",""),
                   prior["schema"] if prior else "신규",old_default,conversion,status,test]
    table("features.csv",["위치","설명","GSettings 키","형식","새 기본값","v41 스키마","v41 기본값",
                          "이전 정책","검증 범주","관찰 범위·시험"],rows())
    print("GTK sessions",len(sessions),"shared actions",len(actions&keys.keys()),
          "asserted value changes",len(controls),"pages",len(PAGES),"prior",len(old))

if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("sessions",nargs="+",help="ui test result folders under evidence")
    args=parser.parse_args()
    data=read(LAB/"v41-inventory.json")
    settings(data,args.sessions)
    original(data)
