import Gio from 'gi://Gio';
import GLib from 'gi://GLib';

const player='org.mpris.MediaPlayer2.Player';
const xml='<node><interface name="'+player+'">'+
    ['PlayPause','Next','Previous'].map(name=>'<method name="'+name+'"/>').join('')+
    '<method name="Seek"><arg type="x" direction="in"/></method>'+
    '<signal name="Seeked"><arg type="x"/></signal>'+
    '<property access="read" name="Position" type="x"/><property access="read" name="Rate" type="d"/>'+
    '<property access="read" name="PlaybackStatus" type="s"/><property access="read" name="Metadata" type="a{sv}"/>'+
    ['CanGoPrevious','CanGoNext','CanPause','CanPlay','CanControl','CanSeek'].map(name=>
        '<property access="read" name="'+name+'" type="b"/>').join('')+'</interface></node>';

export class Player {
    constructor(name,status='Playing',position=13000000) {
        this.calls=[];
        this.title=name;
        this.name='org.mpris.MediaPlayer2.'+name;
        this.PlaybackStatus=status;
        this.start=GLib.get_monotonic_time();
        this.elapsed=position;
        this.Rate=1;
        this.CanGoNext=this.CanGoPrevious=this.CanPlay=this.CanPause=this.CanSeek=this.CanControl=true;
        this.bus=Gio.DBusConnection.new_for_address_sync(GLib.getenv('DBUS_SESSION_BUS_ADDRESS'),
            Gio.DBusConnectionFlags.AUTHENTICATION_CLIENT|Gio.DBusConnectionFlags.MESSAGE_BUS_CONNECTION,null,null);
        this.object=Gio.DBusExportedObject.wrapJSObject(xml,this);
        this.object.export(this.bus,'/org/mpris/MediaPlayer2');
        this.owner=Gio.bus_own_name_on_connection(this.bus,this.name,Gio.BusNameOwnerFlags.NONE,null,null);
    }
    get Metadata(){
        return {'xesam:title':new GLib.Variant('s',this.title),'xesam:artist':new GLib.Variant('as',['Wave','山']),
           'mpris:length':new GLib.Variant('x',238000000),'mpris:trackid':new GLib.Variant('o','/dwn/song')};
    }
    get Position(){ return Math.round(this.elapsed+(this.PlaybackStatus==='Playing'?
        (GLib.get_monotonic_time()-this.start)*this.Rate:0)); }
    send(key,signature) {
        this.object.emit_property_changed(key,new GLib.Variant(signature,this[key]));
        this.object.flush();
    }
    Next() { this.calls.push('Next'); }
    Previous() { this.calls.push('Previous'); }
    PlayPause() {
        this.calls.push('PlayPause');
        this.elapsed=this.Position;
        this.start=GLib.get_monotonic_time();
        this.PlaybackStatus=this.PlaybackStatus==='Playing'?'Paused':'Playing';
        this.send('PlaybackStatus','s');
    }
    Seek(offset) {
        this.calls.push(offset);
        this.elapsed=this.Position+offset;
        this.start=GLib.get_monotonic_time();
        this.object.emit_signal('Seeked',new GLib.Variant('(x)',[this.elapsed]));
    }
    destroy() {
        if(!this.owner)return;
        this.object.unexport();
        Gio.bus_unown_name(this.owner);
        this.owner=0;
        this.bus.close(null,null);
    }
}
