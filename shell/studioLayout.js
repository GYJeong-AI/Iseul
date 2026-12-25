import Gio from 'gi://Gio';

// Studio needs current logical extents, never a screenshot or a widget's
// payload. Serve one immutable snapshot from GNOME Shell's existing bus.
// No peer can use this interface to set values, move cards or execute code.
const path='/org/gnome/Shell/Extensions/DesktopWidgetsNext';
const xml='<node><interface name="org.gnome.Shell.Extensions.DesktopWidgetsNext.Layout1">'+
    '<method name="Read"><arg direction="out" type="s" name="bounds"/></method>'+
    '<signal name="Changed"/></interface></node>';

export function studioLayout(life,report) {
    let payload='{}';
    let service;
    try {
        service=Gio.DBusExportedObject.wrapJSObject(xml,{Read:()=>payload});
        service.export(Gio.DBus.session,path);
        life.add(()=>service.unexport());
    } catch (error) {
        report('Studio will use estimated card sizes',error,false);
        return ()=>{};
    }
    return (items,monitors,zoom)=>{
        if(life.destroyed) return;
        const snapshot=JSON.stringify({
            zoom, cards:items.map(({id,width,height})=>[id,width,height]),
            outputs:monitors.map(m=>{
                const {x,y,width,height}=m.workArea??m;
                return [m.index,m.connector,m.primary,m.width,m.height,x-m.x,y-m.y,width,height];
            }),
        });
        if (payload===snapshot) return;
        payload=snapshot;
        service.emit_signal('Changed',null);
    };
}
