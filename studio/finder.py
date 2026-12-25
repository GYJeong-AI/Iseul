"""Local, multilingual navigation. No preference values, filenames or task text are indexed."""
from dataclasses import dataclass
import re
from unicodedata import normalize

from catalog import PAGES
from language import Language
from workspace import SURFACES, WIDGETS

# These describe concepts and affordances, including common names which
# aren't printed on the shorter labels. The displayed title stays canonical.
SCOPES={
    "home":"위젯 바탕화면 내 데스크톱 desktop widgets デスクトップ",
    "appearance":"공통 전체 외관 스타일 위젯 공용 shared style widgets 共通 スタイル",
    "wallpaper":"배경 화면 배경화면 사진 바탕화면 wallpaper background image 背景",
    "calendar":"달력 캘린더 날짜 calendar date カレンダー",
    "todo":"메모 할일 일정 tasks planner list todo メモ やること",
    "storage":"저장 공간 디스크 용량 파티션 남은공간 drive disk space 空き容量",
    "network":"인터넷 다운로드 업로드 트래픽 속도 data traffic bandwidth internet 回線",
    "topbar":"상단 바 패널 메뉴 상태 표시줄 panel menu status bar トップバー パネル",
    "dock":"독 도크 런처 dash launcher ドック",
    "terminal":"터미널 단말기 shell console コンソール",
    "firefox":"브라우저 파이어 폭스 파이어폭스 오로라 유리 효과 테마 Aurora Firefox browser theme profile glass toolbar userChrome ブラウザー テーマ",
    "music":"미디어 음악 플레이어 재생 노래 mpris player media song プレーヤー",
    "folders":"즐겨찾기 폴더 바로가기 bookmark folder shortcut お気に入り",
    "weather":"기상 날씨 일기예보 forecast weather 予報",
    "app":"설정창 앱 환경설정 프로그램 preferences application studio 設定 アプリ",
}
MODE="라이트 밝게 다크 어둡게 시스템 모드 light dark automatic system color scheme mode ライト ダーク システム"
STYLE="테마 유리 리퀴드 글래스 리퀴드글라스 클래식 liquid glass classic theme ガラス リキッドグラス クラシック"
TYPEFACE="폰트 서체 글자 font family typeface フォント"
SUFFIX={
    "visible":"위젯 켜기 끄기 추가 삭제 숨김 표시 on off remove hide enable show 表示",
    "transparency":"투명 반투명 불투명도 opacity transparent 透明度",
    "glass-radius":"모서리 둥글기 라운드 곡률 rounded corners radius 角丸",
    "glass-tint":"색상 농도 명도 tint shade color 色合い",
    "glass-blur":"블러 흐리기 흐림 효과 blur softness ぼかし",
    "glass-refraction":"유리 렌즈 굴절 왜곡 refraction distortion lens 屈折",
    "body-font":TYPEFACE+" 본문 text body 本文",
    "title-font":TYPEFACE+" 제목 title header 見出し",
    "body-size":"폰트 크기 글자 크기 본문 글씨 font size text body 文字 サイズ",
    "title-size":"폰트 크기 글자 크기 제목 글씨 title font size 文字 サイズ",
    "text-color":"글씨 색상 글자색 text colour font color 文字色",
    "mode":MODE,
    "refresh-seconds":"갱신 실시간 시간 간격 새로고침 refresh time update interval live 更新",
    "linked":"공통 외관 재질 연결 독립 개별 shared linked individual override 共通 連携",
    "type-linked":"공통 글자 글꼴 연결 shared type font typography 共通 フォント",
}
SPECIFIC={
    "theme-style":STYLE,"terminal-style":STYLE,"theme-color-mode":MODE,"app-color-mode":MODE,
    "motion-enabled":"애니메이션 움직임 전환 모션 동작 animation transition motion アニメーション",
    "reduce-effects":"저시력 접근성 움직임 줄이기 접근성 효과 reduce motion accessibility 視差効果",
    "safe-backdrop":"플리커 깜빡임 깜박임 파이어폭스 창 흐림 firefox flicker blur my shell bms ちらつき",
    "glass-quality":"고화질 절전 성능 렌더링 품질 power performance quality gpu 省電力",
    "layout-locked":"고정 잠금 이동 해제 끌기 잠그기 drag lock unlock move 固定",
    "drag-hold-ms":"드래그 이동 지연 길게 누름 drag delay press duration 長押し",
    "positions":"자동 정렬 위치 모니터 배치 monitor layout align position 並び替え",
    "widget-scale":"전체 크기 확대 축소 배율 size scale zoom 拡大 縮小",
    "wallpaper-mode":"동영상 영상 움직이는 라이브 gif 비디오 사진 video movie live animated image ライブ 動画",
    "wallpaper-scaling":"비율 채우기 자르기 맞춤 fit crop fill scale 表示",
    "wallpaper-framing":"초점 위치 조정 잘라내기 focus position crop 位置",
    "wallpaper-uri":"파일 불러오기 추가 보관함 최근 사진 이미지 library recent file open ライブラリ",
    "wallpaper-fps":"주사율 프레임 속도 초당 횟수 fps limit refresh rate フレーム",
    "ui-language":"언어 한국어 영어 일본어 language korean english japanese 日本語",
    "weather-location":"장소 이름 도시 위치 지역 검색 location city search 地域 検索",
    "weather-show-rain":"강수 비 눈 rain precipitation 雨",
    "weather-temperature-unit":"섭씨 화씨 celsius fahrenheit 摂氏 華氏",
    "topbar-show-codex":"gpt chatgpt codex 주간 한도 남은 잔여량 리셋 quota limit remaining 使用量 残り",
    "topbar-show-ram":"메모리 시스템 memory メモリ",
    "topbar-show-cpu":"프로세서 사용량 processor utilization 使用率",
    "topbar-show-gpu":"그래픽카드 그래픽 사용률 graphics utilization 使用率",
    "topbar-show-vram":"그래픽 메모리 비디오 메모리 gpu memory video グラフィック",
    "topbar-dialog-transparency":"전원 종료 재시작 로그아웃 확인 창 shutdown restart logout power dialog 電源",
    "topbar-notification-transparency":"알람 알림 팝업 배너 banner notification alert 通知",
    "native-dock":"위치 방향 자동 숨김 앱 목록 아이콘 크기 멀티 모니터 휴지통 dash to dock position auto hide icon size trash 自動非表示 位置 アイコン",
    "terminal-header-transparency":"상단바 제목 표시줄 창 버튼 header title bar buttons タイトルバー",
    "terminal-integration":"ptyxis gnome terminal 프로필 연동 profile connect プロファイル",
    "link-all":"공통 재질 모두 연결 link all shared material 共通",
    "type-all":"공통 글꼴 모두 연결 shared typography link fonts 共通文字",
    "import":"v41 불러오기 이전 마이그레이션 migrate import transfer 移行",
    "restore":"백업 불러오기 복구 restore recover 復元",
    "defaults":"초기화 기본값 복원 reset defaults 初期化",
    "developer-site":"GitHub 깃허브 깃헙 홈페이지 개발자 사이트 웹사이트 developer website ホームページ 開発者のサイト",
}
# Common requests have a canonical entry point. Explicitly scoped queries
# still go to their per-surface controls.
PREFERRED={
    "firefox":("파이어폭스","파이어 폭스","오로라","Aurora","Firefox","브라우저","Firefox 테마","Firefox theme"),
    "appearance":("공통","외관","스타일","共通"),
    "app":("설정","환경설정","preferences","settings","設定"),
    "theme-color-mode":("밝기","화면 모드","다크 모드","라이트 모드","brightness","light mode","dark mode","明るさ"),
    "theme-style":("테마","리퀴드 글래스","theme","liquid glass","テーマ"),
    "widget-scale":("위젯 크기","배율","크기","scale","zoom"),
    "common-body-size":("글자 크기","폰트 크기","글씨 크기","font size","文字サイズ"),
    "common-body-font":("글꼴","폰트","font","typeface","フォント"),
}
SUFFIXES=tuple(sorted(SUFFIX,key=len,reverse=True))

def compact(text):
    return "".join(tokens(text))
def tokens(text):
    return re.findall(r"[^\W_]+",normalize("NFKC",text).casefold())

def initials(korean):
    return "".join(chr(0x1100+(ord(c)-0xac00)//588) for c in korean if '\uac00'<=c<='\ud7a3')

@dataclass(frozen=True,slots=True)
class Result:
    page:str
    field:str|None
    title:str
    group:str
    address:str
    labels:tuple
    qualified:tuple
    words:str
    first:str
    preferred:tuple

    def rank(self,q,terms,cho):
        # Never let a short alias outrank an exact schema key or section.
        if self.address==q:return 0
        if q in self.preferred:return 1
        if q in self.labels:return 1 if not self.field else 2
        if q in self.qualified:return 3
        if cho:return 4 if self.first==q else 7 if q in self.first else None
        if any(value.startswith(q) for value in self.labels):return 4
        if len(q)==1 and q.isascii():
            return 5 if self.address.startswith(q) else None
        if any(q in value for value in self.labels):return 5
        if len(q)==1 and self.field:return None
        if q in self.words:return 6
        if len(terms)>1 and all(word in self.words for word in terms):return 7
        return None

def index(t,actions):
    """Index localised labels and related controls once per language change."""
    languages=[Language(code) for code in ("en","ko","ja")]
    action_maps=[actions(lang) for lang in languages]
    out=[]
    for page,keys in PAGES.items():
        groups=[lang.name(page) for lang in languages]
        additional=[]
        if page=="app":additional.extend(action_maps[0])
        if page=="dock":additional.append("native-dock")
        if page=="appearance":additional.extend(("link-all","type-all"))
        if page in SURFACES:additional.append(page+"-linked")
        if page in WIDGETS:additional.append(page+"-type-linked")
        for key in (None,*keys,*additional):
            suffix=next((kind for kind in SUFFIXES
                         if key and key.endswith("-"+kind)),None)
            if key is None:labels=groups
            elif key in action_maps[0]:labels=[m[key] for m in action_maps]
            elif key=="native-dock":labels=["System dock settings","시스템 독 설정","システムのドック設定"]
            elif key=="link-all":labels=["Link all materials","재질 모두 연결","素材をすべてリンク"]
            elif key=="type-all":labels=["Shared typography","공통 글자 설정","共通の文字設定"]
            else:
                translated={"linked":"linked-appearance","type-linked":"linked-type"}.get(suffix,key)
                labels=[lang.title(translated) for lang in languages]
            names=tuple(compact(text) for text in labels)
            pairs=tuple(form for a,b in zip(groups,names) for form in
                        (compact(a)+b,b+compact(a))) if key else ()
            fragments=[key or page,page,*groups,*labels,*pairs,SCOPES.get(page,""),SPECIFIC.get(key,"")]
            if suffix and (key not in SPECIFIC or key.endswith("-transparency")):
                fragments.append(SUFFIX[suffix])
                # Korean/Japanese compound nouns are often typed without spaces.
                fragments.extend(group+word for group in groups[1:] for word in SUFFIX[suffix].split()
                                 if len(word)>1 and not word.isascii())
            words=" ".join(compact(f) for f in fragments if f)
            out.append(Result(page,key,labels[t.index],groups[t.index],compact(key or page),
                names,pairs,words,initials(labels[1]),tuple(map(compact,PREFERRED.get(key or page,())))))
    return tuple(out)

def find(catalog,raw):
    terms=tokens(raw)
    q="".join(terms)
    if not q:return []
    cho=len(q)>1 and all('\u1100'<=c<='\u1112' for c in q)
    # In an ambiguous typography search, prefer the text used throughout
    # the surface. A specific title match still outranks a generic font.
    ranked=[(rank,not (item.field or "").endswith("-body-font"),i,item)
            for i,item in enumerate(catalog) if (rank:=item.rank(q,terms,cho)) is not None]
    return [item for *_,item in sorted(ranked)]
