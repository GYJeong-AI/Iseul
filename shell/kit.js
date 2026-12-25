import Clutter from 'gi://Clutter';
import GLib from 'gi://GLib';
import St from 'gi://St';
import Pango from 'gi://Pango';
import {verticalBox} from '../platform/core/shellCompat.js';
import {Lifetime} from '../platform/core/lifecycle.js';

export const center=Clutter.ActorAlign.CENTER;
export const box=(vertical=false,style='dwn-row')=>new St.BoxLayout({
    ...(vertical?verticalBox():{}),style_class:style,x_expand:true});
export function label(text='',style='',expand=false) {
    const actor=new St.Label({text,style_class:style,y_align:center,x_expand:expand});
    actor.clutter_text.ellipsize=Pango.EllipsizeMode.END;
    return actor;
}
// During a resource scale transition St.Icon can attach its new texture
// between the parent allocation and Clutter's stage-view walk. Give that
// child the already negotiated icon box immediately. The next native layout
// remains authoritative. Only icons created by this application are touched.
export function symbolic(props) {
    const widget=new St.Icon(props);
    widget.connect('child-added',(icon,texture)=>{
        if(!icon.mapped || texture.has_allocation() || !icon.get_stage()) return;
        const w=icon.width,h=icon.height;
        if(w>=1 && h>=1) texture.allocate(new Clutter.ActorBox({x1:0,y1:0,x2:w,y2:h}));
    });
    return widget;
}
export function action(icon,name,callback) {
    const button=new St.Button({child:symbolic({icon_name:icon,icon_size:16}),
        accessible_name:name,can_focus:true,reactive:true,track_hover:true,
        style_class:'dwn-control',y_align:center});
    button.desktopWidgetsControl=true;
    button.connect('clicked',callback);
    return button;
}
export function write(actor,value) {
    if(actor.text!==value) actor.text=value;
}
export function rowButton(name,callback) {
    const button=new St.Button({can_focus:true,reactive:true,track_hover:true,
        accessible_name:name,style_class:'dwn-selection',x_expand:true});
    button.connect('clicked',callback);
    return button;
}
export function language(settings) {
    const mode=settings.get_string('ui-language');
    return mode==='system' ? GLib.get_language_names()[0].slice(0,2) : mode;
}
export function words(settings) {
    const lang=language(settings);
    return (en,ko,ja)=>lang==='ko'?ko:lang==='ja'?ja:en;
}

export class Tile {
    constructor(context,id,name) {
        this.id=id;
        this.context=context;
        this.settings=context.settings;
        this.life=new Lifetime();
        this.t=words(this.settings);
        const names={calendar:['달력','カレンダー'],todo:['할 일','タスク'],storage:['저장공간','ストレージ'],
            folders:['즐겨찾기','お気に入り'],network:['네트워크','ネットワーク'],weather:['날씨','天気'],
            music:['음악','音楽']};
        name=this.t(name,...names[id]);
        this.actor=box(true,'dwn-card dwn-'+id);
        this.actor.name='dwn-'+id;
        this.actor.accessible_name=name;
        this.actor.reactive=true;
        this.header=box();
        this.title=label(name,'dwn-title',true);
        this.title.accessible_name=name+' · '+this.t('Move','이동','移動');
        this.title.reactive=true;
        this.title.can_focus=true;
        this.header.add_child(this.title);
        this.actor.add_child(this.header);
        this.edit=action('view-more-horizontal-symbolic',this.t('Edit','설정','設定')+' '+name,()=>this.openOptions());
        this.edit.add_style_class_name('dwn-properties');
        this.header.add_child(this.edit);
        this.life.connect(this.title,'button-press-event',(_a,e)=>{
            if(e.get_button()!==3) return Clutter.EVENT_PROPAGATE;
            this.openOptions();
            return Clutter.EVENT_STOP;
        });
    }
    openOptions() { this.context.open(this.id); }
    watch(keys,handler) {
        for(const key of keys) this.life.connect(this.settings,'changed::'+key,handler);
    }
    setActive(active) {
        if(this.active===active) return;
        this.active=active;
        this.onActivity?.(active);
    }
    destroy() {
        this.setActive(false);
        this.life.destroy();
    }
}

// Page even with no wheel or hover available. Only one page of row actors
// has to exist. A focusable control remains under keyboard focus at each end.
export class Pager {
    constructor(tile,limit,change) {
        this.tile=tile;
        this.limit=limit;
        this.index=0;
        this.actor=box();
        this.actor.hide();
        const step=delta=>{
            const next=this.index+delta;
            if(next<0 || next>=this.pages) return;
            this.index=next;
            change();
        };
        this.prev=action('go-previous-symbolic',tile.t('Previous page','이전 페이지','前のページ'),()=>step(-1));
        this.next=action('go-next-symbolic',tile.t('Next page','다음 페이지','次のページ'),()=>step(1));
        this.count=label('','dwn-muted dwn-page',true);
        for(const child of [this.prev,this.count,this.next]) this.actor.add_child(child);
    }
    update(total) {
        this.pages=Math.ceil(total/this.limit);
        this.index=Math.max(0,Math.min(this.index,this.pages-1));
        const offset=this.index*this.limit;
        if(this.lastTotal===total && this.lastIndex===this.index) return offset;
        this.lastTotal=total;
        this.lastIndex=this.index;
        const focus=global.stage.get_key_focus();
        const set=(control,enabled)=>{
            control.can_focus=enabled;
            control.reactive=enabled;
            control.opacity=enabled?255:100;
        };
        const visible=this.pages>1;
        set(this.prev,this.index>0);
        set(this.next,this.index+1<this.pages);
        this.actor.visible=visible;
        if(visible) write(this.count,(this.index+1)+' / '+this.pages);
        if((focus===this.prev || focus===this.next) && !focus.reactive)
            (visible ? (this.prev.reactive?this.prev:this.next) : this.tile.title).grab_key_focus();
        return offset;
    }
}
