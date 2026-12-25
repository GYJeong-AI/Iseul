import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {Tile,action,box,label,write} from './kit.js';
import {Lifetime} from '../platform/core/lifecycle.js';

const prefix='org.mpris.MediaPlayer2.';
const player='org.mpris.MediaPlayer2.Player';
const path='/org/mpris/MediaPlayer2';
const bus='org.freedesktop.DBus';
function value(proxy,key) { return proxy?.get_cached_property(key)?.deepUnpack(); }
function timecode(micros) {
    const sec=Math.max(0,Math.round(micros/1e6));
    return Math.floor(sec/60)+':'+String(sec%60).padStart(2,'0');
}
export class Music extends Tile {
    constructor(context) {
        super(context,'music','Music');
        this.players=new Map();
        this.pinned=null;
        this.epoch=0;
        this.track=label('','dwn-rate');
        this.artist=label('','dwn-muted');
        this.time=label('','dwn-muted');
        this.controls=box();
        this.pick=action('audio-x-generic-symbolic',this.t('Choose player','플레이어 변경','プレーヤーを選択'),()=>{
            const names=[...this.players].filter(([,p])=>p.proxy).map(([name])=>name);
            if (!names.length) return;
            // From automatic mode, the first click must change the player.
            // Cycling beyond the last explicit choice restores automatic mode.
            if(this.pinned) this.pinned=names[names.indexOf(this.pinned)+1]??null;
            else this.pinned=names[(names.indexOf(this.current?.get_name())+1)%names.length];
            this.render();
        });
        this.header.insert_child_at_index(this.pick,1);
        this.buttons=new Map();
        for(const [key,glyph,title,offset] of [
            ['Previous','skip-backward',this.t('Previous','이전 곡','前の曲')],
            ['Rewind','seek-backward',this.t('Back 10 s','10초 전','10秒戻る'),-10],
            ['PlayPause','playback-start',this.t('Play or pause','재생 또는 일시정지','再生と一時停止')],
            ['Forward','seek-forward',this.t('Skip 10 s','10초 후','10秒進む'),10],
            ['Next','skip-forward',this.t('Next','다음 곡','次の曲')]]) {
            const button=action('media-'+glyph+'-symbolic',title,()=>this.command(key,offset));
            button.x_expand=true;
            this.controls.add_child(button);
            this.buttons.set(key,button);
        }
        for(const item of [this.track,this.artist,this.time,this.controls]) this.actor.add_child(item);
        this.render();
    }
    onActivity(active) {
        this.session?.destroy();
        this.session=null;
        for(const entry of this.players.values()) entry.life.destroy();
        this.players.clear();
        this.current=null;
        ++this.epoch;
        if(!active) return;
        const session=this.session=new Lifetime();
        const cancel=this.cancel=new Gio.Cancellable();
        session.add(()=>cancel.cancel());
        const connection=Gio.DBus.session;
        const sub=connection.signal_subscribe(bus,bus,'NameOwnerChanged','/org/freedesktop/DBus',null,
            Gio.DBusSignalFlags.NONE,(_conn,_sender,_path,_iface,_sig,parameters)=>{
                const [name,,owner]=parameters.deepUnpack();
                if(!name.startsWith(prefix)) return;
                this.players.get(name)?.life.destroy();
                this.players.delete(name);
                if(this.pinned===name&&!owner) this.pinned=null;
                if(owner) this.watchPlayer(name);
                this.render();
            });
        session.add(()=>connection.signal_unsubscribe(sub));
        connection.call(bus,'/org/freedesktop/DBus',bus,'ListNames',null,null,Gio.DBusCallFlags.NONE,
            1800,cancel,(conn,result)=>{
                if(session.destroyed) return;
                try {
                    const [names]=conn.call_finish(result).deepUnpack();
                    for(const name of names) if(name.startsWith(prefix)) this.watchPlayer(name);
                } catch { this.render(); }
            });
    }
    watchPlayer(name) {
        if(this.players.has(name)) return;
        const entry={life:new Lifetime(),proxy:null};
        this.players.set(name,entry);
        Gio.DBusProxy.new_for_bus(Gio.BusType.SESSION,Gio.DBusProxyFlags.DO_NOT_AUTO_START,
            null,name,path,player,this.cancel,(_source,result)=>{
                if(entry.life.destroyed) return;
                try {
                    const proxy=Gio.DBusProxy.new_for_bus_finish(result);
                    if(!proxy.get_name_owner()) throw new Error('Player left');
                    entry.proxy=proxy;
                    entry.life.connect(proxy,'g-properties-changed',(_p,fields)=>{
                        const updates=fields.deepUnpack();
                        this.render();
                        if(this.current===proxy && updates.Position!==undefined)
                            this.setPosition(value(proxy,'Position'));
                    });
                    entry.life.connect(proxy,'g-signal',(_p,_s,signal,args)=>{
                        if(signal==='Seeked' && this.current===proxy)
                            this.setPosition(args.deepUnpack()[0]);
                    });
                } catch { entry.life.destroy(); this.players.delete(name); }
                this.render();
            });
    }
    command(key,offset) {
        const proxy=this.current;
        if(!proxy || !this.buttons.get(key).reactive) return;
        const args=offset?new GLib.Variant('(x)',[offset*1e6]):null;
        proxy.call(offset?'Seek':key,args,Gio.DBusCallFlags.NO_AUTO_START,1800,this.cancel,(src,res)=>{
            try { src.call_finish(res); }
            catch { if(this.current===src) write(this.artist,this.t('Unavailable','사용 불가','利用不可')); }
        });
    }
    setPosition(position) {
        ++this.epoch;
        this.position=Math.max(0,Number.isFinite(position)?position:0);
        this.started=GLib.get_monotonic_time();
        this.showTime();
    }
    projected() {
        const delta=this.playing?(GLib.get_monotonic_time()-this.started)*this.rate:0;
        return Math.max(0,Math.min(this.duration||Infinity,(this.position??0)+delta));
    }
    resync(proxy) {
        // Position is not a continuously notified MPRIS property. Read only
        // at timeline boundaries. A subsequent seek invalidates older replies.
        const epoch=this.epoch;
        proxy.call('org.freedesktop.DBus.Properties.Get',new GLib.Variant('(ss)',[player,'Position']),
            Gio.DBusCallFlags.NO_AUTO_START,1600,this.cancel,(src,res)=>{
                try {
                    const [field]=src.call_finish(res).deepUnpack();
                    if(this.epoch===epoch && this.current===src && field?.get_type_string()==='x')
                        this.setPosition(field.unpack());
                } catch { /* Continue the local monotonic timeline if unsupported. */ }
            });
    }
    showTime() {
        if(!this.current || !this.session) return;
        this.session.cancel(this.clock);
        const display=this.projected();
        write(this.time,timecode(display)+(this.duration?' / '+timecode(this.duration):''));
        if(this.playing && this.rate && !(this.duration>0 && display>=this.duration && this.rate>0)) {
            const shift=(display/1e6+.5)%1;
            const step=this.rate>0?1-shift:shift;
            const ms=Math.min(2000,Math.max(120,Math.ceil(1000*step/Math.abs(this.rate))+4));
            this.clock=this.session.timeout(ms,()=>this.showTime());
        }
    }
    render() {
        const available=[...this.players.values()].map(x=>x.proxy).filter(Boolean);
        const proxy=this.players.get(this.pinned)?.proxy ??
            available.find(p=>value(p,'PlaybackStatus')==='Playing') ?? available[0];
        this.session?.cancel(this.clock);
        const metadata=value(proxy,'Metadata')??{};
        const name=proxy?.get_name().slice(prefix.length)??'';
        const text=key=>{
            const field=metadata[key]?.unpack?.();
            return typeof field==='string'?field.replace(/[\0-\x1f\x7f]/g,' ').trim().slice(0,300):'';
        };
        const title=text('xesam:title');
        const artists=metadata['xesam:artist']?.deepUnpack?.();
        const artist=Array.isArray(artists)?artists.filter(x=>typeof x==='string').slice(0,8).join(', ').slice(0,300):
            text('xesam:artist');
        const track=text('mpris:trackid')||text('xesam:url')||title;
        const status=value(proxy,'PlaybackStatus');
        const rate=value(proxy,'Rate');
        const speed=Number.isFinite(rate)?rate:1;
        const changed=proxy!==this.current||track!==this.trackId;
        const sync=changed||status!==this.status||speed!==this.rate;
        const cursor=this.projected();
        const duration=metadata['mpris:length']?.unpack?.();
        this.duration=Number.isFinite(duration)&&duration>0?duration:0;
        this.trackId=track;
        this.status=status;
        this.rate=speed;
        this.playing=status==='Playing';
        this.current=proxy;
        this.pick.visible=available.length>1;
        this.pick.accessible_name=this.t('Choose player','플레이어 변경','プレーヤーを選択')+' · '+
            (this.pinned?name:this.t('Automatic','자동','自動'));
        write(this.track,title||name||this.t('No player','재생 앱 없음','プレーヤーなし'));
        write(this.artist,[artist,this.pinned===proxy?.get_name()?name:''].filter(Boolean).join(' · '));
        this.artist.visible=!!this.artist.text;
        this.time.visible=!!proxy;
        if(sync) {
            this.setPosition(status==='Stopped'?0:changed?value(proxy,'Position'):cursor);
            if(proxy && status!=='Stopped') this.resync(proxy);
        } else this.showTime();
        for(const [key,button] of this.buttons) {
            const capability={PlayPause:this.playing?'CanPause':'CanPlay',Previous:'CanGoPrevious',
                Next:'CanGoNext',Rewind:'CanSeek',Forward:'CanSeek'}[key];
            const enabled=!!value(proxy,'CanControl') && !!value(proxy,capability);
            button.reactive=button.can_focus=enabled;
            button.opacity=enabled?255:96;
        }
        this.buttons.get('PlayPause').child.icon_name=this.playing?'media-playback-pause-symbolic':'media-playback-start-symbolic';
    }
}
