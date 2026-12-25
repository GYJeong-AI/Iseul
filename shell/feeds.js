import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import St from 'gi://St';
import Pango from 'gi://Pango';
import {StorageMonitor} from '../platform/core/storageMonitor.js';
import {drawStorageBar,storageSize,storageTotals} from '../platform/shared/storageModel.js';
import {THEME_STYLE,isLiquid} from '../platform/shared/themeStyle.js';
import {WeatherMonitor} from '../platform/core/weatherMonitor.js';
import {weatherLocation,weatherCondition} from '../platform/shared/weatherModel.js';
import {decodeFolders} from '../platform/shared/foldersModel.js';
import {Tile,Pager,box,action,label,write,rowButton,center,symbolic} from './kit.js';

function chart(height,paint) {
    const area=new St.DrawingArea({height,x_expand:true,reactive:false});
    area.connect('repaint',actor=>{
        const cr=actor.get_context();
        try { paint(cr,...actor.get_surface_size()); }
        finally { cr.$dispose(); }
    });
    return area;
}

export class Storage extends Tile {
    constructor(context) {
        super(context,'storage','Storage');
        this.figure=label(this.t('Loading…','확인 중…','確認中…'),'dwn-number');
        this.bar=chart(9,(cr,w,h)=>drawStorageBar(cr,w,h,this.parts,isLiquid(this.settings)));
        this.watch([THEME_STYLE],()=>this.bar.queue_repaint());
        this.parts=[];
        this.rows=new Map();
        this.list=box(true,'dwn-list');
        const breakdown=box(true,'dwn-list');
        this.pathLabel=label('','dwn-muted');
        this.pathLabel.clutter_text.ellipsize=Pango.EllipsizeMode.MIDDLE;
        this.detail=label('','dwn-muted');
        this.reserve=label('','dwn-muted');
        this.problem=label('','dwn-muted');
        this.pager=new Pager(this,4,()=>this.page());
        for(const amount of [this.figure,this.detail,this.reserve]) {
            amount.clutter_text.line_wrap=true;
            amount.clutter_text.line_wrap_mode=Pango.WrapMode.WORD_CHAR;
            amount.clutter_text.ellipsize=Pango.EllipsizeMode.NONE;
        }
        for(const field of [this.pathLabel,this.detail,this.reserve]) breakdown.add_child(field);
        this.breakdown=breakdown;
        for(const actor of [this.figure,this.bar,this.pager.actor,this.list,breakdown,this.problem])
            this.actor.add_child(actor);
        this.bar.hide();
        this.problem.hide();
        this.describe();
        const interval=()=>this.settings.get_int('storage-refresh-seconds');
        this.monitor=new StorageMonitor(snapshot=>this.render(snapshot),{interval:interval(),active:false});
        this.watch(['storage-refresh-seconds'],()=>this.monitor.setInterval(interval()));
        this.watch(['storage-show-detail'],()=>this.describe());
        this.life.add(()=>this.monitor.destroy());
        this.life.add(context.adapter.connectResume(()=>this.monitor.refresh()));
    }
    onActivity(active) { this.monitor.setActive(active); }
    describe() {
        const visible=this.volumes??[];
        const part=visible.find(p=>p.key===this.hovered) ?? visible.find(p=>p.key===this.selected) ?? visible[0];
        this.detail.visible=!!part && this.settings.get_boolean('storage-show-detail');
        this.breakdown.visible=this.detail.visible;
        this.pathLabel.visible=this.detail.visible && (this.parts.length>1 || part.path!=='/');
        this.reserve.visible=this.detail.visible && part.reserved>0;
        if(!this.detail.visible) return;
        const space=storageSize(part.free,{precise:true})+' / '+storageSize(part.size);
        if(this.pathLabel.visible) write(this.pathLabel,part.path);
        write(this.detail,this.pathLabel.visible ? space : this.t('Total','전체','合計')+'  '+storageSize(part.size));
        if(this.reserve.visible) write(this.reserve,this.t('Reserved','예약 공간','予約領域')+'  '+storageSize(part.reserved));
        const description=part.path+', '+space+(part.reserved?', '+this.reserve.text:'');
        if(this.detail.accessible_name!==description) this.detail.accessible_name=description;
    }
    render(snapshot) {
        const {parts}=snapshot;
        const previous=this.parts;
        // Compare exact byte counters. Comparing successive ratios to an
        // epsilon lost an arbitrarily large number of small writes.
        const changed=previous.length!==parts.length || parts.some((p,i)=>{
            const old=previous[i];
            return p.key!==old.key || p.color!==old.color || p.path!==old.path ||
                p.size!==old.size || p.used!==old.used || p.free!==old.free || p.reserved!==old.reserved;
        });
        if(!changed && this.failedCount===snapshot.failed && this.hasSnapshot)return;
        this.hasSnapshot=true;
        this.failedCount=snapshot.failed;
        this.parts=parts;
        const totals=storageTotals(parts);
        const status=parts.length ? storageSize(totals.free,{precise:true})+' '+this.t('free','남음','空き'):
            this.t('No local volumes','로컬 디스크 없음','ディスクなし');
        write(this.figure,snapshot.failed && !parts.length?this.t('Unavailable','확인 불가','取得不可'):status);
        this.bar.visible=parts.length>0;
        this.problem.visible=!!snapshot.failed && !!parts.length;
        if(this.problem.visible) write(this.problem,this.t('Unavailable','확인 불가','取得不可')+' · '+snapshot.failed);
        if(changed && parts.length)this.bar.queue_repaint();
        this.page();
    }
    page() {
        const offset=this.pager.update(this.parts.length);
        const parts=this.volumes=this.parts.slice(offset,offset+this.pager.limit);
        for(const [key,row] of this.rows) {
            if(!parts.some(p=>p.key===key)) { row.destroy(); this.rows.delete(key); }
        }
        for(const [index,part] of parts.entries()) {
            let row=this.rows.get(part.key);
            if(!row) {
                row=rowButton(part.path,()=>{this.selected=part.key;this.describe();});
                const line=box();
                row.titleLabel=label('','',true);
                row.titleLabel.clutter_text.ellipsize=Pango.EllipsizeMode.MIDDLE;
                row.valueLabel=label('');
                line.add_child(row.titleLabel);
                line.add_child(row.valueLabel);
                row.child=line;
                row.connect('notify::hover',()=>{
                    this.hovered=row.hover?part.key:null;
                    this.describe();
                });
                row.connect('key-focus-in',()=>{this.selected=part.key;this.describe();});
                this.rows.set(part.key,row);
                this.list.add_child(row);
            }
            if(this.list.get_child_at_index(index)!==row) this.list.set_child_at_index(row,index);
            const name=part.path==='/'?this.t('System','시스템','システム'):
                part.path==='/home'?this.t('Home','홈','ホーム'):
                part.path==='/work'?this.t('Work','작업','作業'):part.name;
            const percent=Math.round(part.ratio*100)+'%';
            write(row.titleLabel,name);
            write(row.valueLabel,this.t(percent+' used',percent+' 사용',percent+' 使用'));
            const description=name+', '+part.path+', '+row.valueLabel.text+', '+storageSize(part.free,{precise:true})+
                ' '+this.t('free','남음','空き');
            if(row.accessible_name!==description) row.accessible_name=description;
        }
        this.describe();
    }
}

export class Favorites extends Tile {
    constructor(context) {
        super(context,'folders','Favorites');
        this.list=box(true,'dwn-list');
        this.actor.add_child(this.list);
        this.pager=new Pager(this,5,()=>this.page());
        this.actor.insert_child_below(this.pager.actor,this.list);
        this.watch(['folders-locations'],()=>this.refresh());
        this.refresh();
    }
    refresh() {
        this.pager.index=0;
        try { this.folders=decodeFolders(this.settings.get_string('folders-locations')); }
        catch { this.folders=null; }
        this.page();
    }
    page() {
        this.list.destroy_all_children();
        const offset=this.pager.update(this.folders?.length??0);
        if(!this.folders) {
            this.list.add_child(label(this.t('Check folder list','폴더 목록 확인','リストを確認')));
            return;
        }
        if(!this.folders.length) {
            const name=this.t('Add folder','폴더 추가','フォルダーを追加');
            const add=rowButton(name,()=>this.context.open('folders'));
            add.child=label(name);
            this.list.add_child(add);
        }
        for(const folder of this.folders.slice(offset,offset+this.pager.limit)) {
            const entry=rowButton(folder.name,()=>this.open(folder.uri));
            const line=box();
            line.add_child(symbolic({icon_name:'folder-symbolic',icon_size:17,y_align:center}));
            const name=label(folder.name,'',true);
            name.clutter_text.ellipsize=Pango.EllipsizeMode.MIDDLE;
            line.add_child(name);
            entry.child=line;
            this.list.add_child(entry);
        }
    }
    open(uri) {
        Gio.AppInfo.launch_default_for_uri_async(uri,global.create_app_launch_context(0,-1),null,(_obj,result)=>{
            try { Gio.AppInfo.launch_default_for_uri_finish(result); }
            catch(e) { if(!this.life.destroyed) this.context.reportError('Folder unavailable',e); }
        });
    }
}
export class Network extends Tile {
    constructor(context) {
        super(context,'network','Network');
        this.status=label('','dwn-muted');
        this.actor.add_child(this.status);
        const rates=box();
        this.down=label('↓ —','dwn-rate',true);
        this.up=label('↑ —','dwn-rate',true);
        rates.add_child(this.down);
        rates.add_child(this.up);
        this.actor.add_child(rates);
        this.points=[];
        this.plot=chart(36,(cr,w,h)=>{
            if(this.points.length<2) return;
            const peak=Math.max(1,...this.points);
            if(isLiquid(this.settings)) cr.setSourceRGB(68/255,156/255,234/255);
            else cr.setSourceRGBA(.20,.67,.97,.92);
            cr.setLineWidth(2.2);
            const dx=w/19;
            for(const [i,value] of this.points.entries()) {
                const x=(20-this.points.length+i)*dx,y=h-2-(h-4)*value/peak;
                if(i===0) cr.moveTo(x,y); else cr.lineTo(x,y);
            }
            cr.stroke();
        });
        this.actor.add_child(this.plot);
        const graph=()=>{
            this.plot.visible=this.settings.get_boolean('network-show-graph');
            if(this.plot.visible)this.plot.queue_repaint();
        };
        graph();
        this.watch(['network-show-graph',THEME_STYLE],graph);
        this.watch(['network-interface','network-refresh-seconds'],()=>this.onActivity(this.active));
    }
    onActivity(active) {
        this.unsubscribe?.();
        this.unsubscribe=null;
        if(this.points.length>=2 && this.plot.visible)this.plot.queue_repaint();
        this.points.length=0;
        if(!active) return;
        this.unsubscribe=this.context.engine.subscribe('n',this.settings.get_int('network-refresh-seconds'),
            sample=>this.render(sample.net ?? ['',null,null]),this.settings.get_string('network-interface'));
    }
    render([name,down,up]) {
        const speed=bytes=>bytes===null?'—':storageSize(bytes)+'/s';
        write(this.down,'↓ '+speed(down));
        write(this.up,'↑ '+speed(up));
        write(this.status,!name?this.t('Disconnected','연결 없음','未接続'):
            down===null?this.t('Measuring…','측정 중…','測定中…'):name);
        // A missing connection or a full, constant history yields exactly
        // the same path. Keep sampling even when there is nothing to paint.
        const n=this.points.length;
        if(down===null) {
            this.points.length=0;
            if(n<2)return;
        } else {
            if(n===20 && this.points.every(value=>value===down))return;
            this.points.push(down);
            if(n===20)this.points.shift();
            if(!n)return;
        }
        if(this.plot.visible)this.plot.queue_repaint();
    }
}

export class Weather extends Tile {
    constructor(context) {
        super(context,'weather','Weather');
        this.place=label('','dwn-muted');
        const name=this.t('Choose a city','지역 선택','都市を選択');
        this.choose=rowButton(name,()=>context.open('weather'));
        const prompt=box();
        prompt.add_child(symbolic({icon_name:'find-location-symbolic',icon_size:19,y_align:center}));
        prompt.add_child(label(name,'',true));
        prompt.add_child(symbolic({icon_name:'go-next-symbolic',icon_size:16,y_align:center}));
        this.choose.child=prompt;
        this.actor.add_child(this.choose);
        const row=box();
        this.icon=symbolic({icon_name:'weather-few-clouds-symbolic',icon_size:26,y_align:center});
        this.temperature=label('','dwn-number',true);
        row.add_child(this.icon);
        row.add_child(this.temperature);
        this.detail=label('');
        this.hours=box();
        this.note=label('','dwn-muted');
        for(const item of [this.place,row,this.detail,this.hours,this.note]) this.actor.add_child(item);
        this.monitor=new WeatherMonitor(snapshot=>this.render(snapshot));
        this.life.add(()=>this.monitor.destroy());
        const configure=()=>{
            const raw=this.settings.get_string('weather-location');
            this.location=weatherLocation(raw);
            this.monitor.configure(raw,this.settings.get_string('weather-temperature-unit'),
                this.settings.get_int('weather-refresh-minutes'));
            this.render(this.monitor.snapshot);
        };
        this.watch(['weather-location','weather-temperature-unit','weather-refresh-minutes',
            'weather-show-hourly','weather-show-rain'],configure);
        configure();
    }
    onActivity(active) { this.monitor.setActive(active); }
    render({data,loading,stale,error}) {
        this.choose.visible=!this.location;
        this.place.visible=!!this.location;
        this.temperature.get_parent().visible=!!this.location;
        this.note.visible=!!this.location;
        write(this.place,this.location?.name ?? '');
        write(this.temperature,data ? Math.round(data.temp)+data.unit:'—');
        this.hours.destroy_all_children();
        this.detail.visible=!!data;
        this.icon.visible=!!data;
        this.hours.visible=!!data && this.settings.get_boolean('weather-show-hourly');
        if(data) {
            this.icon.icon_name=weatherCondition(data.code)[1];
            const feels=this.t('Feels like','체감','体感');
            write(this.detail,'↑ '+Math.round(data.high)+'°    ↓ '+Math.round(data.low)+'°    '+feels+' '+Math.round(data.feels)+'°');
            if(this.hours.visible) {
                const zone=GLib.TimeZone.new_identifier(data.timezone) ?? GLib.TimeZone.new_utc();
                for(const hour of data.hours) {
                    const column=box(true,'dwn-hour');
                    column.add_child(label(GLib.DateTime.new_from_unix_utc(hour.time).to_timezone(zone).format('%H:%M'),'dwn-muted'));
                    column.add_child(label(Math.round(hour.temp)+'°'));
                    if(this.settings.get_boolean('weather-show-rain') && hour.rain!==null)
                        column.add_child(label(hour.rain+'%','dwn-muted'));
                    this.hours.add_child(column);
                }
            }
        }
        const status=loading?this.t('Updating…','갱신 중…','更新中…'):stale?this.t('Cached','마지막 예보','前回の予報'):
            error?this.t('Forecast unavailable','예보 확인 불가','予報なし'):'Open-Meteo';
        write(this.note,status);
    }
}
