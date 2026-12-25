import Gio from 'gi://Gio';
import {Extension} from 'resource:///org/gnome/shell/extensions/extension.js';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {Lifetime} from './platform/core/lifecycle.js';
import {ShellAdapter} from './platform/core/shellAdapter.js';
import {WallpaperController} from './platform/wallpaper/controller.js';
import {NativeDockTheme} from './platform/core/nativeDockTheme.js';
import {Terminals} from './shell/terminals.js';
import {SurfaceSettings} from './shell/settings.js';
import {Telemetry} from './shell/telemetry.js';
import {Board} from './shell/board.js';
import {Panel} from './shell/panel.js';
import {words} from './shell/kit.js';

const legacy='desktop-widgets@local';

export default class DesktopWidgetsNext extends Extension {
    enable() {
        this.life=new Lifetime();
        this.errors=new Set();
        this.raw=this.getSettings();
        this.life.connect(Main.extensionManager,'extension-state-changed',(_manager,extension)=>{
            if(extension.uuid===legacy) this.sync();
        });
        this.sync();
    }
    sync() {
        const old=Main.extensionManager.lookup(legacy);
        // Let the current desktop retain exclusive ownership of actors and
        // terminal profiles. Also handle enabling the old extension second.
        if(old && [1,8].includes(old.state)) {
            this.closeSession();
            if(!this.errors.has(legacy)) {
                this.errors.add(legacy);
                Main.notify('Iseul',words(this.raw)(
                    'Iseul will start when you turn off Desktop Widgets v41.',
                    '기존 Desktop Widgets v41을 끄면 Iseul이 시작됩니다.',
                    'Desktop Widgets v41 をオフにすると Iseul が起動します。'));
            }
            return;
        }
        if(this.session || !this.life) return;
        const session=this.session=new Lifetime();
        const own=object=>{ session.add(()=>object.destroy()); return object; };
        const reportError=this.report.bind(this);
        try {
            const settings=own(new SurfaceSettings(this.raw));
            const adapter=own(new ShellAdapter(reportError));
            const engine=own(new Telemetry(this.path+'/dw-engine',reportError));
            session.add(adapter.connectResume(()=>engine.wake()));
            const open=page=>{
                try {
                    Gio.Subprocess.new(['/usr/bin/python3','-B',this.path+'/studio/main.py','--page='+page],
                        Gio.SubprocessFlags.NONE);
                } catch(error) { reportError('Studio could not start',error); }
            };
            const context={settings,adapter,engine,reportError,open};
            this.board=own(new Board(context));
            const optional=(key,active,create)=>{
                if(!active) {
                    this[key]?.destroy();
                    this[key]=null;
                } else if(!this[key]) {
                    try { this[key]=create(); }
                    catch(error) { reportError('Feature unavailable: '+key,error); }
                }
            };
            const refresh=()=>{
                const on=settings.get_boolean('theme-enabled');
                optional('panel',on && settings.get_boolean('topbar-visible'),()=>new Panel(context));
                optional('dock',on && settings.get_boolean('dock-visible'),()=>new NativeDockTheme(context));
                const allow=on && this.raw.get_boolean('terminal-integration') && this.raw.get_boolean('terminal-theme-enabled');
                optional('terminal',allow,()=>new Terminals(this.path,reportError,words(this.raw)(
                    'Check terminal integration in Next. Some settings could not be changed.',
                    '터미널 설정 일부를 변경할 수 없습니다. Next에서 연동을 확인하세요.',
                    '一部の端末設定を変更できません。Next の連携を確認してください。')));
            };
            session.add(()=>{
                for(const key of ['panel','dock','terminal']) {
                    try { optional(key,false); } catch(error) { reportError(key,error,false); }
                }
            });
            for(const key of ['theme-enabled','topbar-visible','dock-visible','terminal-integration','terminal-theme-enabled'])
                session.connect(settings,'changed::'+key,refresh);
            refresh();
            try {
                this.wallpaper=own(new WallpaperController({settings,adapter,path:this.path,reportError}));
                this.wallpaper.start();
            } catch(error) { reportError('Wallpaper unavailable',error); }
        } catch(error) {
            this.closeSession();
            throw error;
        }
    }
    report(message,error,notify=true) {
        if(!this.errors || this.errors.has(message)) return;
        this.errors.add(message);
        console.warn('[Iseul] '+message+' '+(error?.stack ?? ''));
        if(notify) Main.notifyError('Iseul',message);
    }
    closeSession() {
        this.session?.destroy();
        this.session=null;
        this.board=null;
        this.wallpaper=null;
    }
    disable() {
        this.life?.destroy();
        this.life=null;
        this.closeSession();
        this.raw=null;
        this.errors=null;
    }
}
