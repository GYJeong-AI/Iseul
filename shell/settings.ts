// One route per backend change. Linked values are resolved here, never copied
// over someone’s custom settings when a common slider moves.
type Signal=(settings:SurfaceSettings,key:string)=>void;
type Raw={
    connect(signal:string,callback:(settings:Raw,key:string)=>void):number;
    disconnect(id:number):void;
    get_int(k:string):number; get_double(k:string):number;
    get_boolean(k:string):boolean; get_string(k:string):string; get_strv(k:string):string[];
    set_int(k:string,n:number):boolean; set_string(k:string,v:string):boolean;
    settings_schema:{list_keys():string[]};
};

const settingsPattern=/^(calendar|todo|network|weather|music|folders|storage|topbar|dock)-(glass-radius|glass-blur|glass-refraction|glass-tint|transparency)$/;

const typePattern=/^(calendar|todo|network|weather|music|folders|storage)-(title-font|body-font|title-size|body-size|text-color)$/;

export class SurfaceSettings {
    private links:Set<string>;
    private typography:Set<string>;
    private serial=0;
    private signal:number;
    private listeners=new Map<number,{key:string,callback:Signal}>();
    constructor(private raw: Raw) {
        this.links=new Set(raw.get_strv('linked-appearance'));
        this.typography=new Set(raw.get_strv('linked-type'));
        this.signal=raw.connect('changed', (_,key)=>this.changed(key));
        // GSettings only emits changed for values read after signal connection.
        for(const key of raw.settings_schema.list_keys()) {
            (raw as Raw & {get_value(key:string):unknown}).get_value(key);
        }
    }
    private resolve(key:string):string {
        const match=settingsPattern.exec(key);
        if(match && this.links.has(match[1])) return 'common-'+match[2];
        const type=typePattern.exec(key);
        return type && this.typography.has(type[1]) ? 'common-'+type[2] : key;
    }
    private changed(key:string) {
        const type=key==='linked-type';
        const relink=key==='linked-appearance'||type;
        const old=type?this.typography:this.links;
        const current=relink?new Set(this.raw.get_strv(key)):old;
        if(type) this.typography=current;
        else if(relink) this.links=current;
        for(const [id,entry] of [...this.listeners]) {
            if(!this.listeners.has(id)) continue;
            const group=entry.key.split('-')[0];
            const affected=relink && (type?typePattern:settingsPattern).test(entry.key) && old.has(group)!==current.has(group);
            if(affected || this.resolve(entry.key)===key || entry.key==='*') {
                try { entry.callback(this,entry.key==='*' ? key : entry.key); }
                catch(error) { console.error('Iseul: '+key, error); }
            }
        }
    }
    connect(signal:string,callback:Signal) {
        const key=signal==='changed'?'*':signal.replace(/^changed::/,'');
        this.listeners.set(++this.serial,{key,callback});
        return this.serial;
    }
    disconnect(id:number) { this.listeners.delete(id); }
    destroy() {
        this.listeners.clear();
        this.raw.disconnect(this.signal);
    }
    get_boolean(key:string) { return this.raw.get_boolean(key); }
    get_string(key:string) { return this.raw.get_string(this.resolve(key)); }
    get_int(key:string) { return this.raw.get_int(this.resolve(key)); }
    get_double(key:string) { return this.raw.get_double(this.resolve(key)); }
    set_string(key:string,value:string) { return this.raw.set_string(key,value); }
    set_int(key:string,value:number) { return this.raw.set_int(this.resolve(key),value); }
}
