import Gio from 'gi://Gio';

export const COMMON_MODE='theme-color-mode';
export const systemAppearance=new Gio.Settings({schema_id:'org.gnome.desktop.interface'});

export function colorMode(settings, id) {
    if(id==='terminal') return 'dark';
    const override=id ? settings.get_string(id+'-mode') : 'inherit';
    const mode=override==='inherit' ? settings.get_string(COMMON_MODE) : override;
    if(mode!=='system') return mode;
    return systemAppearance.get_string('color-scheme')==='prefer-dark' ? 'dark':'light';
}
export function widgetInk(settings,id) {
    const custom=settings.get_string(id+'-text-color');
    if(/^#[a-f0-9]{6}$/i.test(custom)) return custom;
    return colorMode(settings,id)==='light' ? '#112237':'#f7faff';
}
export function watchCommonMode(life,settings,id,refresh) {
    const sync=()=>{if(settings.get_string(id+'-mode')==='inherit') refresh();};
    life.connect(settings,'changed::'+COMMON_MODE,sync);
    life.connect(systemAppearance,'changed::color-scheme',()=>{
        if(settings.get_string(COMMON_MODE)==='system') sync();
    });
}
