"""Translated interface strings. User text and weekday labels stay unmodified."""
from gi.repository import GLib

NAMES={
 "home":("My desktop","내 데스크톱","デスクトップ"),
 "appearance":("Appearance","공통 외관","外観"),
 "wallpaper":("Wallpaper","배경화면","壁紙"),
 "calendar":("Calendar","달력","カレンダー"),
 "todo":("To-do","할 일","タスク"),
 "storage":("Storage","저장공간","ストレージ"),
 "folders":("Favorites","즐겨찾기","お気に入り"),
 "network":("Network","네트워크","ネットワーク"),
 "weather":("Weather","날씨","天気"),
 "music":("Music","음악","音楽"),
 "topbar":("Top bar","상단바","トップバー"),
 "dock":("Dock","독","ドック"),
 "terminal":("Terminal","터미널","端末"),
 "firefox":("Firefox","Firefox","Firefox"),
 "app":("App settings","앱 설정","アプリ設定"),
}
ICONS=dict(zip(NAMES,[
    "user-desktop-symbolic","applications-graphics-symbolic","preferences-desktop-wallpaper-symbolic",
    "x-office-calendar-symbolic","view-list-symbolic","drive-harddisk-symbolic","folder-symbolic",
    "network-wired-symbolic","weather-few-clouds-symbolic","audio-x-generic-symbolic",
    "view-more-horizontal-symbolic","view-app-grid-symbolic","utilities-terminal-symbolic",
    "web-browser-symbolic","preferences-system-symbolic"]))
LABELS={
    "theme-enabled":("Desktop theme","데스크톱 테마 사용","テーマを有効にする"),
    "theme-style":("Material","재질","素材"),
    "theme-color-mode":("Desktop brightness","데스크톱 밝기","デスクトップの外観"),
    "app-color-mode":("App brightness","앱 밝기","アプリの外観"),
    "motion-enabled":("Motion","동작 효과","アニメーション"),
    "safe-backdrop":("Wallpaper behind menus","창 대신 배경화면만 굴절","壁紙のみを屈折"),
    "glass-quality":("Rendering","렌더링 품질","レンダリング"),
    "glass-radius":("Corner radius","모서리 반경","角の丸み"),
    "glass-tint":("Tint","색 농도","色の濃さ"),
    "glass-blur":("Blur","흐림","ぼかし"),
    "glass-refraction":("Refraction","굴절","屈折"),
    "transparency":("Transparency","투명도","透明度"),
    "widget-scale":("Widget scale","위젯 배율","ウィジェット倍率"),
    "drag-hold-ms":("Hold to move","길게 누르는 시간","長押しの時間"),
    "layout-locked":("Lock layout","위치 잠금","配置をロック"),
    "width":("Width","너비","幅"),
    "title-font":("Title typeface","제목 글꼴","見出しのフォント"),
    "body-font":("Body typeface","본문 글꼴","本文のフォント"),
    "title-size":("Title size","제목 크기","見出しのサイズ"),
    "body-size":("Body size","본문 크기","本文のサイズ"),
    "text-color":("Text color","글자색","文字色"),
    "mode":("Brightness","밝기","明るさ"),
    "calendar-highlight-today":("Highlight today","오늘 강조","今日を強調"),
    "calendar-week-start":("Week starts on","한 주의 시작","週の始まり"),
    "todo-animation-ms":("Completion duration","완료 효과 시간","完了時の効果"),
    "storage-refresh-seconds":("Refresh interval","저장공간 갱신 간격","ストレージ更新間隔"),
    "storage-show-detail":("Volume details","파티션 상세 정보","ボリュームの詳細"),
    "network-interface":("Network interface","네트워크 인터페이스","インターフェース"),
    "network-show-graph":("Show graph","사용량 그래프","グラフを表示"),
    "network-refresh-seconds":("Refresh interval","네트워크 갱신 간격","ネットワーク更新間隔"),
    "weather-temperature-unit":("Temperature unit","온도 단위","気温の単位"),
    "weather-show-hourly":("Hourly forecast","시간별 예보","時間ごとの天気"),
    "weather-show-rain":("Chance of rain","강수 확률","降水確率"),
    "weather-refresh-minutes":("Refresh interval","날씨 갱신 간격","天気更新間隔"),
    "topbar-height":("Bar height","상단바 높이","バーの高さ"),
    "topbar-menu-transparency":("Menu transparency","메뉴 투명도","メニューの透明度"),
    "topbar-notification-transparency":("Notification transparency","알림 투명도","通知の透明度"),
    "topbar-dialog-transparency":("Dialog transparency","시스템 대화상자 투명도","ダイアログの透明度"),
    "dock-menu-transparency":("Menu and tooltip transparency","메뉴·도움말 투명도","メニューとヒントの透明度"),
    "topbar-show-codex":("GPT weekly remaining","GPT 주간 잔여량","GPT 週間残量"),
    "panel-refresh-seconds":("CPU and RAM interval","CPU·RAM 갱신 간격","CPUとRAMの更新間隔"),
    "terminal-theme-enabled":("Terminal theme","터미널 테마","端末のテーマ"),
    "terminal-integration":("Connect terminal profiles","터미널 프로필 연동","端末プロファイルと連携"),
    "terminal-style":("Terminal material","터미널 재질","端末の素材"),
    "terminal-transparency":("Background transparency","본문 배경 투명도","背景の透明度"),
    "terminal-header-transparency":("Header transparency","제목 표시줄 투명도","タイトルバーの透明度"),
    "wallpaper-mode":("Source","배경 유형","壁紙の種類"),
    "wallpaper-scaling":("Fit","화면 맞춤","表示方法"),
    "wallpaper-muted":("Mute","음소거","ミュート"),
    "wallpaper-loop":("Repeat","반복 재생","リピート"),
    "wallpaper-pause-battery":("Pause on battery","배터리 사용 시 정지","バッテリー時に停止"),
    "wallpaper-pause-fullscreen":("Pause in full screen","전체 화면에서 정지","全画面で停止"),
    "wallpaper-fps":("Frame rate","프레임 속도","フレームレート"),
    "wallpaper-max-width":("Decode width","디코딩 너비","デコード幅"),
    "reduce-effects":("Reduce app effects","앱 효과 줄이기","アプリの効果を減らす"),
    "ui-language":("Language","언어","言語"),
    "weather-location":("City","지역","都市"),
    "folders-locations":("Folders","폴더 목록","フォルダー"),
    "wallpaper-uri":("Choose file","파일 선택","ファイルを選択"),
    "wallpaper-fallback-uri":("Fallback image","대체 이미지","代替画像"),
    "positions":("Layout","배치","配置"),
    "wallpaper-framing":("Framing","표시 영역","表示位置"),
}
for metric in ("cpu","ram","gpu","vram"):
    LABELS["topbar-show-"+metric]=(metric.upper(),)*3

class Language:
    def __init__(self,mode):
        self.code=GLib.get_language_names()[0][:2] if mode=="system" else mode
        self.index={"ko":1,"ja":2}.get(self.code,0)

    def __call__(self,en,ko,ja):
        return (en,ko,ja)[self.index]

    def name(self,page):
        return NAMES[page][self.index]

    def title(self,key):
        if key in LABELS:
            return LABELS[key][self.index]
        return LABELS[key.partition("-")[2]][self.index]
