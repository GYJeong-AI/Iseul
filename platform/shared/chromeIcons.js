import Gio from 'gi://Gio';
const root=Gio.File.new_for_uri(import.meta.url).get_parent().get_parent();
export function chromeIcon(name){
    const file=name==='settings'?'dw-control-centre-symbolic.svg':'dw-trash-solid-symbolic.svg';
    return new Gio.FileIcon({file:root.get_child(`app/icons/${file}`)});
}
