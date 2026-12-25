// Paint behind Dialog.Dialog, inside the modal background stack. Do not place
// anything inside the native card or its button/content containers.
import Clutter from 'gi://Clutter';
import GObject from 'gi://GObject';
import St from 'gi://St';
import {Lifetime} from './lifecycle.js';
import {GlassSurface} from './glassSurface.js';
import {PopupSettings} from './popupGlass.js';

const Layer=GObject.registerClass(class DwnDialogLayer extends St.Widget {
    _init(props) {
        super._init(props);
        // A texture resize must not invalidate the modal or its monitor stack.
        if(typeof this.set_no_layout==='function') this.set_no_layout(true);
        else this.set_flags(Clutter.ActorFlags.NO_LAYOUT);
    }
    vfunc_get_preferred_width() { return [0,0]; }
    vfunc_get_preferred_height() { return [0,0]; }
    vfunc_allocate(box) {
        this.set_allocation(box);
        this.owner?.position();
    }
});

export function canAttach(dialog,card) {
    const layout=dialog?.dialogLayout;
    return !!layout && card.get_parent()===layout && layout.get_parent()===dialog.backgroundStack &&
        layout.get_layout_manager() instanceof Clutter.BinLayout &&
        dialog.backgroundStack?.get_layout_manager() instanceof Clutter.BinLayout;
}

export class DialogPlate {
    constructor(dialog,card,{adapter,settings,reportError}) {
        this.life=new Lifetime();
        this.card=card;
        this.layout=dialog.dialogLayout;
        this.layer=new Layer({name:'dwn-dialog-layer',reactive:false,x_expand:true,y_expand:true});
        this.layer.owner=this;
        this.layer.connect('destroy',actor=>{actor.owner=null;this.layer=null;});
        try {
            this.factor=St.ThemeContext.get_for_stage(global.stage);
            const material=new PopupSettings(settings,()=>card.width/this.factor.scale_factor,26,'topbar','dialog');
            const content=new St.Widget({reactive:false});
            this.glass=new GlassSurface(content,null,material,'topbar',adapter,reportError);
            this.glass.actor.reactive=false;
            this.glass.actor.hide();
            this.layer.add_child(this.glass.actor);
            dialog.backgroundStack.insert_child_below(this.layer,this.layout);
            for(const actor of [card,this.layout]) {
                for(const prop of ['mapped','allocation','opacity','scale-x','scale-y','pivot-point','translation-y','translation-x'])
                    this.life.connect(actor,'notify::'+prop,()=>this.position());
            }
            this.position();
        } catch(error) {
            this.destroy();
            throw error;
        }
    }
    position() {
        if(this.pending || this.life.destroyed || !this.layer || !this.glass || this.glass._disposed) return;
        this.pending=true;
        try {
            const src=this.card,actor=this.glass.actor;
            const layout=this.layout;
            if(!src.mapped || !layout.mapped) {
                this.life.cancel(this.late);
                this.late=0;
                actor.hide();
                return;
            }
            if(!this.layer.has_allocation() || !layout.has_allocation() || !src.has_allocation()) {
                // BinLayout can reuse an unchanged allocation on reopen. In
                // that case no notify::allocation follows notify::mapped.
                if(!this.late && !this.retrying) {
                    this.late=this.life.timeout(1,()=>{
                        this.late=0;
                        this.retrying=true;
                        this.position();
                        this.retrying=false;
                    });
                }
                return;
            }
            // The layer and the layout have the same parent, including during
            // fractional scaling, modal animation and monitor reconfiguration.
            const [lx,ly]=this.layer.get_transformed_position();
            const [lw,lh]=this.layer.get_transformed_size();
            const [sx,sy]=src.get_transformed_position();
            const [sw,sh]=src.get_transformed_size();
            if(lw<=0||lh<=0||src.width<=0||src.height<=0||sw<=0||sh<=0) return;
            const rx=this.layer.width/lw, ry=this.layer.height/lh;
            const x=(sx-lx)*rx,y=(sy-ly)*ry;
            if(![x,y,rx,ry,sw,sh].every(Number.isFinite)) return;
            const w=src.width,h=src.height;
            if(!actor.visible) actor.show();
            actor.opacity=Math.round(src.opacity*layout.opacity/255);
            actor.set_scale(sw*rx/w,sh*ry/h);
            if(this.width!==w||this.height!==h){
                this.width=w;
                this.height=h;
                actor.set_size(w,h);
                this.glass._refresh();
            }
            actor.set_translation(x,y,0);
            actor.allocate(new Clutter.ActorBox({x1:0,y1:0,x2:w,y2:h}));
            this.glass._geometry();
        } finally {this.pending=false;}
    }
    destroy() {
        if(this.life.destroyed) return;
        this.life.destroy();
        if(this.layer) this.layer.owner=null;
        this.glass?.destroy();
        this.layer?.destroy();
        this.glass=null;
    }
}
