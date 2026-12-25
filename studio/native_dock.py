"""Read native dock preferences. Next has no second copy of these controls."""
from pathlib import Path
from dataclasses import dataclass
from gi.repository import Gio,GLib

KEY='org.gnome.shell.extensions.dash-to-dock'
DASH='dash-to-dock@micxgx.gmail.com'
UBUNTU='ubuntu-dock@ubuntu.com'
SIGNALS=('dock-position','dash-max-icon-size','dock-fixed','autohide','intellihide',
         'show-trash','show-show-apps-button','show-apps-at-top','extend-height','multi-monitor')

@dataclass(frozen=True)
class Profile:
    available:bool=False
    side:str='bottom'
    size:int=46
    auto:bool=False
    trash:bool=False
    apps:bool=False
    first:bool=False
    extend:bool=False
    multiple:bool=False

    @property
    def vertical(self):return self.side in {'left','right'}

    def description(self,t):
        if not self.available:
            return t('Sample layout · native dock settings unavailable',
                     '예시 배치 · 시스템 독 설정을 찾을 수 없습니다',
                     '表示例 · ドック設定が見つかりません')
        name={'left':t('Left','왼쪽','左'),'right':t('Right','오른쪽','右'),
              'bottom':t('Bottom','아래','下'),'top':t('Top','위','上')}[self.side]
        mode=t('Auto-hide','자동 숨김','自動的に隠す') if self.auto else t('Fixed','고정','固定')
        return f'{name}  ·  {self.size} px  ·  {mode}'

def installed():
    for root in (GLib.get_user_data_dir(),*GLib.get_system_data_dirs()):
        for uuid in (DASH,UBUNTU):
            path=Path(root)/'gnome-shell/extensions'/uuid
            if (path/'metadata.json').is_file():yield path

def schema(paths):
    default=Gio.SettingsSchemaSource.get_default()
    model=default.lookup(KEY,True)
    if model:return model
    for path in paths:
        folder=path/'schemas'
        if not (folder/'gschemas.compiled').is_file():continue
        try:
            source=Gio.SettingsSchemaSource.new_from_directory(str(folder),default,False)
            model=source.lookup(KEY,False)
            if model:return model
        except GLib.Error:continue
    return None

def command(paths):
    installed_ids={p.name for p in paths}
    if UBUNTU in installed_ids and GLib.get_os_info('ID')=='ubuntu' and GLib.find_program_in_path('gnome-control-center'):
        return ['gnome-control-center','ubuntu']
    if DASH in installed_ids and GLib.find_program_in_path('gnome-extensions'):
        return ['gnome-extensions','prefs',DASH]
    return None

class NativeDock:
    def __init__(self):
        paths=list(installed())
        self.model=schema(paths)
        self.command=command(paths)
        self.settings=Gio.Settings(settings_schema=self.model) if self.model and self.model.get_path() else None
        self.profile=self.read()

    def read(self):
        if not self.settings:return Profile()
        def value(key,fallback):
            if not self.model.has_key(key):return fallback
            current=self.settings.get_value(key).unpack()
            return current if type(current) is type(fallback) else fallback
        side=value('dock-position','BOTTOM').lower()
        if side not in ('left','right','top','bottom'):side='bottom'
        return Profile(True,side,max(12,min(160,value('dash-max-icon-size',46))),
            not value('dock-fixed',True) and (value('autohide',False) or value('intellihide',False)),
            value('show-trash',False),value('show-show-apps-button',True),
            value('show-apps-at-top',False),value('extend-height',False),value('multi-monitor',False))

    def refresh(self,key):
        if key not in SIGNALS:return False
        profile=self.read()
        if self.profile==profile:return False
        self.profile=profile
        return True

def arrange(profile,width,height,scale,top=0,detail=False):
    """Fit a sample of five applications and optional native controls."""
    count=5+int(profile.apps)+int(profile.trash)
    icon=profile.size
    gap=round(min(16,max(5,icon*.26)))
    span=(icon+gap)*count+gap
    deep=icon+2*gap
    vertical=profile.vertical
    axial=max(1,height-top) if vertical else width
    transverse=width if vertical else max(1,height-top)
    scale=max(.005,min(scale,axial*.94/span,transverse*.90/deep))
    edge=min(9*scale,transverse*.05)
    if profile.extend:span=axial/scale
    if vertical:
        w,h=deep*scale,span*scale
        x=(width-w)/2 if detail else (edge if profile.side=="left" else width-edge-w)
        y=top+(axial-h)/2
    else:
        w,h=span*scale,deep*scale
        y=top+(transverse-h)/2 if detail else (top+edge if profile.side=="top" else height-edge-h)
        x=(width-w)/2
    extent=(h if vertical else w)
    offset=(extent-scale*((icon+gap)*count-gap))/2
    marks=[]
    for i in range(count):
        a=offset+i*scale*(icon+gap)
        inset=gap*scale
        marks.append((x+(inset if vertical else a),y+(a if vertical else inset)))
    return (x,y,w,h),scale,icon*scale,marks,deep*scale+edge*2
