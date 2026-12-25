"""Settings catalogue. A setting has a single owner, even with shortcut controls."""
from workspace import MATERIAL, SURFACES, WIDGETS, TEXT
from language import LABELS

COMMON=tuple("common-"+k for k in MATERIAL)
TYPE_KEYS=tuple("common-"+k for k in TEXT)
TYPOGRAPHY=("mode",)+TEXT
EXTRAS={
 "calendar":("calendar-week-start","calendar-highlight-today"),
 "todo":("todo-animation-ms",),
 "folders":("folders-locations",),
 "network":("network-interface","network-show-graph","network-refresh-seconds"),
 "storage":("storage-show-detail","storage-refresh-seconds"),
 "weather":("weather-location","weather-temperature-unit","weather-show-hourly",
            "weather-show-rain","weather-refresh-minutes"),
 "music":(),
 "topbar":("topbar-height","topbar-show-cpu","topbar-show-ram","topbar-show-gpu",
           "topbar-show-vram","topbar-show-codex","panel-refresh-seconds","topbar-menu-transparency",
           "topbar-notification-transparency","topbar-dialog-transparency","topbar-body-font","topbar-body-size"),
 "dock":("dock-menu-transparency",),
}
PAGES={
 "home":("layout-locked","positions","widget-scale","drag-hold-ms"),
 "appearance":("theme-enabled","theme-style","theme-color-mode","motion-enabled","safe-backdrop",
               "glass-quality")+COMMON+TYPE_KEYS,
 "wallpaper":tuple('wallpaper-'+k for k in ('mode','uri','fallback-uri','scaling','framing','muted',
      'loop','pause-battery','pause-fullscreen','fps','max-width')),
 **{k:(k+"-visible",)+EXTRAS[k]+tuple(k+"-"+sub for sub in
             ((("width",)+TYPOGRAPHY) if k in WIDGETS else ("mode",))+MATERIAL) for k in SURFACES},
 "terminal":("terminal-integration","terminal-theme-enabled","terminal-style","terminal-transparency",
             "terminal-header-transparency"),
 "firefox":(),  # explicitly managed outside the desktop settings and backups
 "app":("app-color-mode","reduce-effects","ui-language"),
}
# These keys are retained for lossless import / export. The compositor uses
# native sizing and text metrics for the dock, status bar and their controls.
COMPAT={"terminal-light-transparency","terminal-theme-mode","todo-opacity",
        "dock-icon-size","dock-position"} | {
            k+'-'+sub for k in ('topbar','dock') for sub in ("width",)+TYPOGRAPHY[1:]
            if k!="topbar" or sub not in ("body-font","body-size")}
LABELS.update({
 "layout-locked":("Lock layout","위치 잠금","配置をロック"),
 "linked-type":("Use shared typography","공통 글자 설정 사용","共通の文字設定を使用"),
 "linked-appearance":("Use shared material","공통 재질 사용","共通の素材を使用"),
 "terminal-theme-enabled":("Dark terminal","다크 터미널 테마","ダーク端末テーマ"),
})
for k in SURFACES:
    LABELS[k+"-visible"]=("Show on desktop","데스크톱에 표시","デスクトップに表示")

def choice_labels(t):
    return {
        "auto":t("Automatic","자동","自動"),"system":t("System","시스템","システム"),"inherit":t("Desktop","공통","共通"),
        "dark":t("Dark","다크","ダーク"),"light":t("Light","라이트","ライト"),
        "classic":t("Classic","클래식","クラシック"),"liquid":t("Liquid Glass","리퀴드 글래스","リキッドグラス"),
        "off":t("System","시스템","システム"),"image":t("Image","사진","画像"),
        "live":t("Video / GIF","동영상·GIF","動画・GIF"),
        "cover":t("Fill","채우기","拡大"),"contain":t("Fit","맞추기","全体表示"),
        "stretch":t("Stretch","늘리기","引き伸ばす"),
        "celsius":t("Celsius °C","섭씨 °C","摂氏 °C"),"fahrenheit":t("Fahrenheit °F","화씨 °F","華氏 °F"),
        "balanced":t("Full effects","모든 효과","すべての効果"),
        "power-saving":t("Low power","절전","省電力"),
        "ko":"한국어","en":"English","ja":"日本語",
        0:t("Sunday","일요일","日曜日"),1:t("Monday","월요일","月曜日")
    }

def unit_label(t,key):
    if key.endswith("-ms"): return " ms"
    if key.endswith("-seconds"): return t(" s","초","秒")
    if key.endswith("-minutes"): return t(" min","분","分")
    if key.endswith("-fps"): return " fps"
    if key.endswith(("-transparency","-glass-tint","-glass-refraction","-scale")): return "%"
    return " px"

def title(t,key):
    return t.title(key)
