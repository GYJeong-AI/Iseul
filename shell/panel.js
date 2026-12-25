import Clutter from 'gi://Clutter';
import GObject from 'gi://GObject';
import Graphene from 'gi://Graphene';
import Shell from 'gi://Shell';
import St from 'gi://St';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import * as PanelMenu from 'resource:///org/gnome/shell/ui/panelMenu.js';
import * as Popup from 'resource:///org/gnome/shell/ui/popupMenu.js';
import {Lifetime} from '../platform/core/lifecycle.js';
import {PanelPolish} from '../platform/core/panelPolish.js';
import {ChromeMaterial} from '../platform/core/chromeMaterial.js';
import {GlassSurface} from '../platform/core/glassSurface.js';
import {chromeOptions} from '../platform/core/shellCompat.js';
import {CodexQuota} from '../platform/core/codexQuota.js';
import {colorMode,watchCommonMode,systemAppearance} from '../platform/shared/colorMode.js';
import {label,words,write,symbolic} from './kit.js';

const percent=n=>Number.isFinite(n)?Math.round(n)+'%':'—';
const gib=n=>(n/1073741824).toFixed(1);

// During login Shell zooms uiGroup around the monitor centre. Stage
// coordinates already include that transform; using them to place a child
// of uiGroup applies it twice and leaves a stale offset after the zoom.
const origin=new Graphene.Point3D({x:0,y:0,z:0});
const relativeOrigin=(actor,parent)=>actor.apply_relative_transform_to_point(parent,origin);

// Shell centres the line box. Pango's visible ink can sit lower (Korean
// plus numerals) or higher (some Latin fonts). Move only the text, never
// the input region, the clock button, the indicator or the glass capsule.
export function alignClock(clock,owner) {
    const text=clock?.clutter_text;
    if(!text?.get_layout || text.translation_y!==0)return;
    // On Shell shutdown (or a date button replacement) the label may be
    // disposed before its extension. Do not wait until disable() to cancel
    // the queued stage callback or disconnect the actor's own signals.
    const life=new Lifetime();
    let shifted=0,pending=0,pattern='';
    const apply=()=>{
        if(life.destroyed)return;
        global.stage.disconnect(pending);
        pending=0;
        if(!text.mapped || !text.has_allocation() || text.translation_y!==shifted)return;
        const layout=text.get_layout();
        const [ink,logical]=layout.get_pixel_extents();
        if(!(ink.height>0 && logical.height>0 && text.height>0))return;
        // Clutter.Text rasterizes to integer-density textures, including
        // fractional desktops. Some older Mutter versions report logical
        // Pango pixels. Recover the coordinate system from the line box.
        const density=Math.max(1,Math.round(logical.height/text.height));
        // Snap to the backing raster grid, not a fraction of a texel.
        const grid=density;
        if(!Main.panel.contains(text))return;
        const ty=relativeOrigin(text,Main.panel).y-shifted;
        const center=Main.panel.height/2;
        const error=ty+(ink.y+ink.height/2)/density-center;
        const limit=Math.max(1,Math.round(text.height*.055));
        // Prefer the existing baseline in half-pixel ties. Never chase the
        // outline of each new second or apply an unbounded displacement.
        const delta=-Math.sign(error)*Math.min(limit,Math.round(Math.max(0,Math.abs(error)*grid-.05))/grid);
        if(delta!==shifted)text.translation_y=shifted=delta;
    };
    const queue=()=>{
        if(!pending && text.mapped)pending=global.stage.connect('before-paint',apply);
    };
    life.connect(text,'destroy',()=>life.destroy());
    life.connect(clock,'destroy',()=>life.destroy());
    life.connect(clock,'style-changed',queue);
    for(const signal of ['notify::allocation','notify::mapped'])
        life.connect(text,signal,queue);
    if(GObject.signal_lookup('resource-scale-changed',text.constructor.$gtype))
        life.connect(text,'resource-scale-changed',queue);
    life.connect(text,'notify::text',()=>{
        const next=text.text.replace(/\p{Nd}+/gu,'0');
        if(next!==pattern){pattern=next;queue();}
    });
    life.add(()=>{
        if(pending)global.stage.disconnect(pending);
        pending=0;
    });
    owner.add(()=>{
        if(life.destroyed)return;
        life.destroy();
        if(shifted && text.translation_y===shifted)text.translation_y=0;
    });
    queue();
}

class PanelSegment {
    constructor(owner,button) {
        this.button=button;
        this.life=new Lifetime();
        this.scale=St.ThemeContext.get_for_stage(global.stage);
        const face=new St.Widget({reactive:false});
        const material=new ChromeMaterial(owner.settings,'topbar',()=>button.width/this.scale.scale_factor);
        this.surface=new GlassSurface(face,null,material,'topbar',owner.adapter,owner.reportError);
        const actor=this.surface.actor;
        // Extension rebasing can invalidate a panel allocation without
        // changing the final box. Wait for that layout before first paint.
        actor.hide();
        this.pending=0;
        this.life.add(()=>{
            if(this.pending) global.stage.disconnect(this.pending);
            this.pending=0;
        });
        Main.layoutManager.addChrome(actor,chromeOptions({affectsInputRegion:false,trackFullscreen:true}));
        Main.uiGroup.set_child_below_sibling(actor,Main.layoutManager.panelBox);
        for(const target of [button,Main.layoutManager.panelBox,Main.panel]) {
            for(const key of ['allocation','mapped','visible','translation-y'])
                this.life.connect(target,'notify::'+key,()=>this.position());
        }
        this.life.connect(Main.sessionMode,'updated',()=>this.position());
        // Resample the backdrop at the final scale even when none of the
        // panel allocations changed during the startup animation.
        this.life.connect(Main.layoutManager,'startup-complete',()=>this.position());
        this.position();
    }
    position(retry=true) {
        const button=this.button;
        const actor=this.surface.actor;
        if(!button.mapped || !button.visible || Main.sessionMode.isLocked || Main.sessionMode.isGreeter) {
            actor.hide();
            return;
        }
        if(!button.has_allocation() || !Main.panel.has_allocation() || button.width<1 || Main.panel.height<1) {
            if(button.width<1 || Main.panel.height<1) actor.hide();
            if(retry && !this.pending) {
                this.pending=global.stage.connect('after-paint',()=>{
                    global.stage.disconnect(this.pending);
                    this.pending=0;
                    this.position(false);
                });
                global.stage.queue_redraw();
            }
            return;
        }
        const parent=actor.get_parent();
        if(!parent?.contains(Main.panel) || !parent.contains(button)) {
            actor.hide();
            return;
        }
        const {x:left}=relativeOrigin(button,parent);
        const {y:top}=relativeOrigin(Main.panel,parent);
        const inset=2*this.scale.scale_factor;
        const width=Math.ceil(button.width),height=Math.max(1,Main.panel.height-2*inset);
        if(![left,top,width,height].every(Number.isFinite)) return;
        actor.set_position(Math.round(left),Math.round(top)+inset);
        if(this.width!==width || this.height!==height) {
            this.width=width;
            this.height=height;
            actor.set_size(width,height);
            this.surface._refresh();
        }
        actor.show();
        this.surface.allocateAt(left,top+inset,width,height);
        this.surface._geometry();
    }
    destroy() {
        this.life.destroy();
        Main.layoutManager.untrackChrome(this.surface.actor);
        this.surface.destroy();
    }
}

export class Panel {
    constructor(context) {
        Object.assign(this,context);
        this.life=new Lifetime();
        this.popups=[];
        this.segments=[];
        this.statements=new Map();
        this.feeds=new Map();
        this.panel=Main.panel;
        this.saved=this.panel.get_style();
        this.clock=this.panel.statusArea.dateMenu?._clockDisplay;
        this.originalClock=this.clock?.get_style?.();
        this.savedSize=Object.fromEntries(['min_height','natural_height','min_height_set','natural_height_set']
            .map(k=>[k,this.panel[k]]));
        try { this.start(); }
        catch(error) { this.destroy(); throw error; }
    }
    start() {
        const t=words(this.settings);
        this.panel.add_style_class_name('dwn-panel');
        this.metrics=new PanelMenu.Button(.5,t('System usage','시스템 사용량','システム使用量'));
        this.strip=new St.BoxLayout({style_class:'dwn-metrics'});
        this.compact=symbolic({icon_name:'utilities-system-monitor-symbolic',style_class:'system-status-icon',visible:false});
        this.strip.add_child(this.compact);
        const names={codex:'GPT',cpu:'CPU',ram:'RAM',gpu:'GPU',vram:'VRAM'};
        for(const [key,name] of Object.entries(names)) {
            const icon=label(name+' —');
            const detail=new Popup.PopupMenuItem(name+' —',{reactive:false});
            this.statements.set(key,{icon,detail,name});
            this.strip.add_child(icon);
            this.life.connect(icon,'style-changed',()=>this.fit());
            this.metrics.menu.addMenuItem(detail);
            this.life.connect(this.settings,'changed::topbar-show-'+key,()=>this.configure());
        }
        this.metrics.add_child(this.strip);
        this.metrics.menu.addMenuItem(new Popup.PopupSeparatorMenuItem());
        const settingsItem=new Popup.PopupMenuItem(t('Edit top bar','상단바 설정','トップバー設定'));
        settingsItem.connect('activate',()=>this.open('topbar'));
        this.metrics.menu.addMenuItem(settingsItem);
        const home=new Popup.PopupMenuItem('Iseul');
        home.connect('activate',()=>this.open('home'));
        this.metrics.menu.addMenuItem(home);
        Main.panel.addToStatusArea('dwn-metrics',this.metrics,0,'right');
        this.shortcut=new PanelMenu.Button(.5,t('Settings','시스템 설정','設定'),true);
        const settingsButton=new St.Button({can_focus:true,accessible_name:t('Settings','시스템 설정','設定'),
            child:symbolic({icon_name:'preferences-system-symbolic',style_class:'system-status-icon'})});
        settingsButton.connect('clicked',()=>Shell.AppSystem.get_default().lookup_app('org.gnome.Settings.desktop')?.activate());
        this.shortcut.add_child(settingsButton);
        this.life.connect(this.settings,'changed::ui-language',()=>{
            const text=words(this.settings);
            this.metrics.accessible_name=text('System usage','시스템 사용량','システム使用量');
            write(settingsItem.label,text('Edit top bar','상단바 설정','トップバー設定'));
            settingsButton.accessible_name=text('Settings','시스템 설정','設定');
            this.shortcut.accessible_name=settingsButton.accessible_name;
        });
        Main.panel.addToStatusArea('dwn-system',this.shortcut,-1,'right');
        for(const button of [this.panel._leftBox,this.panel._centerBox,this.panel._rightBox].filter(Boolean))
            this.segments.push(new PanelSegment(this,button));
        alignClock(this.clock,this.life);
        this.polish=new PanelPolish(this);
        this.life.connect(this.settings,'changed::panel-refresh-seconds',()=>this.configure());
        this.life.connect(Main.sessionMode,'updated',()=>this.configure());
        this.life.connect(Main.layoutManager,'monitors-changed',()=>this.fit());
        this.life.connect(this.panel._rightBox,'notify::allocation',()=>this.fit());
        this.life.connect(this.panel._centerBox,'notify::allocation',()=>this.fit());
        for(const key of ['topbar-mode','theme-style','topbar-height','topbar-body-font','topbar-body-size'])
            this.life.connect(this.settings,'changed::'+key,()=>this.style());
        watchCommonMode(this.life,this.settings,'topbar',()=>this.style());
        for(const setting of ['font-name','text-scaling-factor'])
            this.life.connect(systemAppearance,'changed::'+setting,()=>this.style());
        this.life.connect(St.ThemeContext.get_for_stage(global.stage),'notify::scale-factor',()=>this.style());
        this.style();
        this.configure();
    }
    style() {
        const s=this.settings;
        const light=colorMode(s,'topbar')==='light';
        const requested=s.get_int('topbar-height');
        const size=s.get_int('topbar-body-size');
        const family=s.get_string('topbar-body-font').replace(/[;{}"\\\n\r]/g,'');
        const font=family==='system'?'':'font-family:"'+family+'";';
        const textStyle=font+'font-size:'+size+'px;font-weight:600;';
        this.strip.set_style(textStyle);
        for(const {icon} of this.statements.values()) icon.set_style(textStyle);
        if(this.clock?.set_style) {
            this.styledClock=(this.originalClock?this.originalClock+';':'')+textStyle;
            this.clock.set_style(this.styledClock);
        }
        // Shell themes can specify a fixed font on .panel-button and .clock.
        // A 28 px custom face also needs more room than a 24 px request.
        const scale=St.ThemeContext.get_for_stage(global.stage).scale_factor;
        const measured=this.clock?.get_preferred_height?.(-1)?.[1]??0;
        const height=Math.max(requested,Math.ceil(Math.max(size*1.28,measured/scale))+4);
        this.applied=(this.saved?this.saved+';':'')+font+'font-size:'+size+'px;height:'+height+
            'px;min-height:0;padding:0 9px;background-color:transparent;color:'+(light?'#102139':'#f5faff')+';';
        this.panel.set_style(this.applied);
        for(const cls of ['dwn-panel-light','dwn-panel-dark','dwn-liquid']) this.panel.remove_style_class_name(cls);
        this.panel.add_style_class_name(light?'dwn-panel-light':'dwn-panel-dark');
        if(s.get_string('theme-style')==='liquid') this.panel.add_style_class_name('dwn-liquid');
        this.panel.height=height*St.ThemeContext.get_for_stage(global.stage).scale_factor;
        for(const segment of this.segments) segment.position();
        this.fit();
    }
    fit() {
        if(this.fitTimer) return;
        this.fitTimer=this.life.timeout(0,()=>{
            this.fitTimer=0;
            const right=this.panel._rightBox,center=this.panel._centerBox;
            if(!this.metrics.visible || this.panel.width<1) return;
            const scale=St.ThemeContext.get_for_stage(global.stage).scale_factor;
            const fixed=right.get_preferred_width(-1)[1]-this.strip.get_preferred_width(-1)[1];
            const room=(this.panel.width-center.get_preferred_width(-1)[1])/2-fixed-20*scale;
            let used=0;
            const first=this.statements.values().next().value.icon;
            const sample=first.clutter_text.get_layout().copy();
            sample.set_font_description(this.strip.get_theme_node().get_font());
            sample.set_width(-1);
            for(const {icon,detail,name} of this.statements.values()) {
                if(!detail.visible) { icon.visible=false; continue; }
                // Reserve the widest reading once. Avoid oscillating visibility
                // or shifting the entire bar when e.g. CPU changes 9 → 10%.
                sample.set_text(name+' 100%',-1);
                const width=sample.get_pixel_size()[0]+2*scale;
                if(icon.width!==width) icon.set_width(width);
                const next=used+(used?10*scale:0)+width;
                icon.visible=next<=room;
                if(icon.visible) used=next;
            }
            this.compact.visible=used===0;
        });
    }
    route(id,configuration,open) {
        const old=this.feeds.get(id);
        if(old?.configuration===configuration) return;
        if(!configuration) {
            this.feeds.delete(id);
            old?.close();
            return;
        }
        const close=open();
        this.feeds.set(id,{configuration,close});
        old?.close();
    }
    configure() {
        const locked=Main.sessionMode.isLocked || Main.sessionMode.isGreeter;
        const enabled=key=>this.settings.get_boolean('topbar-show-'+key) && !locked;
        let count=0;
        for(const [key,{icon,detail}] of this.statements) {
            icon.visible=detail.visible=enabled(key);
            if(detail.visible) count++;
        }
        this.metrics.visible=count>0;
        this.fit();
        const period=this.settings.get_int('panel-refresh-seconds');
        const cpuRam=(enabled('cpu')?'c':'')+(enabled('ram')?'r':'');
        this.route('system',cpuRam && cpuRam+period,()=>this.engine.subscribe(cpuRam,period,data=>{
            this.set('cpu',data.cpu);
            this.memory('ram',data.ram);
        }));
        const gpuPeriod=Math.max(period,5);
        this.route('gpu',(enabled('gpu')||enabled('vram')) && gpuPeriod,()=>this.engine.subscribe('g',gpuPeriod,data=>{
            this.set('gpu',data.gpu);
            this.memory('vram',data.vram);
        }));
        this.route('codex',enabled('codex'),()=>{
            const quota=new CodexQuota(left=>this.set('codex',left));
            return ()=>quota.destroy();
        });
    }
    memory(key,pair) {
        const [used,total]=pair??[];
        if(!total || !Number.isFinite(used)) this.set(key,null);
        else this.set(key,used/total*100,gib(used)+' / '+gib(total)+' GiB · ');
    }
    set(key,value,description='') {
        const {name,icon,detail}=this.statements.get(key);
        write(icon,name+' '+percent(value));
        write(detail.label,name+'   '+description+percent(value));
    }
    destroy() {
        this.life.destroy();
        for(const feed of this.feeds.values()) feed.close();
        this.feeds.clear();
        this.polish?.destroy();
        for(const segment of this.segments) segment.destroy();
        for(const button of [this.metrics,this.shortcut]){
            if(!button)continue;
            // On 46–51 Panel._onMenuSet connects our menu to the long-lived
            // panel. PopupMenuManager releases its own handlers on destroy
            // but not this one. Close first so banners and grabs are restored.
            try {
                if(button.menu?.isOpen)button.menu.close(false);
                button.menu?.disconnectObject?.(this.panel);
            } catch(error) {
                this.reportError('Panel menu cleanup',error,false);
            } finally {
                button.destroy();
            }
        }
        if(this.clock && this.styledClock && this.clock.get_style()===this.styledClock)
            this.clock.set_style(this.originalClock);
        if(this.panel.get_style()===this.applied) this.panel.set_style(this.saved);
        Object.assign(this.panel,this.savedSize);
        for(const cls of ['dwn-panel','dwn-panel-dark','dwn-panel-light','dwn-liquid'])
            this.panel.remove_style_class_name(cls);
    }
}
