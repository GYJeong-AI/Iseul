import Clutter from 'gi://Clutter';
import Cogl from 'gi://Cogl';
import GObject from 'gi://GObject';
import Shell from 'gi://Shell';

// The liquid widget uses a narrow transmitted lobe plus broad scattered
// light. Both fit in the existing full-resolution separable pass. Preserve
// the second moment of the old Gaussian, without an extra scene copy.
// Sampling integer texel centres works with NEAREST and LINEAR, including
// the integral resource scales at which OffscreenEffect selects NEAREST.
const named=!Shell.GLSLEffect;
const names=Array.from({length:19},(_,i)=>'kernel'+i);
const declaration='uniform float vertical;\n'+names.map(n=>'uniform float '+n+';').join('\n')+'\n';
const generator=(sampler,p,output)=>{
    const pairs=names.slice(1).map((k,i)=>
        'if ('+k+'>0.0) { vec2 d=axis*'+(i+1)+'.0; result+='+
        k+'*(texture2D('+sampler+',uv+d)+texture2D('+sampler+',uv-d)); }'
    ).join('\n');
    return 'vec2 uv='+p+';\nvec2 axis=mix(dFdx(uv),dFdy(uv),vertical);\n'+
        'vec4 result=kernel0*texture2D('+sampler+',uv);\n'+pairs+'\n'+output+'result;\n';
};
function axisType(GTypeName,decl,lookup) {
    return GObject.registerClass({GTypeName},named?
    class extends Clutter.ShaderEffect {
        vfunc_get_static_snippet(){
            const snip=Cogl.Snippet.new(Cogl.SnippetHook.FRAGMENT,decl,null);
            snip.set_replace(lookup('cogl_sampler0','cogl_tex_coord0_in.xy','cogl_color_out=cogl_color_in*'));
            return snip;
        }
    }:class extends Shell.GLSLEffect {
        vfunc_build_pipeline(){
            this.add_glsl_snippet(Cogl.SnippetHook.TEXTURE_LOOKUP,decl,
                lookup('cogl_sampler','cogl_tex_coord.xy','cogl_texel='),true);
        }
    });
}
const Pass=axisType('DwnSoftAxis',declaration,generator);
// A moving client invalidates the blur below a notification on every paint.
// Retain both full-resolution passes and update the kernel only on a setting
// or scale change. Integer offsets work with both GI shader APIs.
const ScenePass=axisType('DwnSceneAxis',
    'uniform float vertical;\nuniform float falloff;\nuniform float extent;\n',
    (sampler,point,output)=>`
    vec2 uv=${point};
    vec2 stepUV=mix(dFdx(uv),dFdy(uv),vertical);
    float ratio=falloff;
    float delta=ratio*ratio;
    float weight=1.0;
    float total=1.0;
    vec4 sum=texture2D(${sampler},uv);
    for(int i=1;i<=int(extent);i++) {
        vec2 offset=float(i)*stepUV;
        weight*=ratio;
        ratio*=delta;
        total+=2.0*weight;
        sum+=weight*(texture2D(${sampler},uv+offset)+texture2D(${sampler},uv-offset));
    }
    ${output}(sum/total);
    `);
function uniform(pass,key,value){
    pass.set_uniform_float(named?key:pass.get_uniform_location(key),1,[value]);
}
function kernel(radius){
    const sigma=Math.max(1,Math.trunc(radius))*.5;
    const extent=2*Math.ceil(1.5*sigma);
    const transmission=.32*Math.min(1,(12-radius)/6);
    const core=Math.max(.4,sigma*.39);
    const halo=Math.sqrt((sigma*sigma-transmission*core*core)/(1-transmission));
    const gaussian=(i,s)=>Math.exp(-.5*i*i/(s*s))/s;
    const values=names.map((_,i)=>i<=extent?
        transmission*gaussian(i,core)+(1-transmission)*gaussian(i,halo):0);
    const sum=values.reduce((a,w,i)=>a+(i?2:1)*w,0);
    return values.map(w=>w/sum);
}
class Separable {
    constructor(actor,Axis) {
        actor.clip_to_allocation=true;
        this.axes=[new Axis(),new Axis()];
        this.axes.forEach((pass,i)=>{
            actor.add_effect_with_name('dwn-axis-'+i,pass);
            uniform(pass,'vertical',i);
        });
    }
    set_enabled(value) {
        for(const p of this.axes)p.set_enabled(value);
    }
}
export class SceneBlur extends Separable {
    constructor(actor){super(actor,ScenePass);}
    get radius(){return this.applied;}
    set radius(value) {
        this.applied=value;
        const sigma=Math.max(1,value)*.5;
        const falloff=Math.exp(-.5/(sigma*sigma));
        const extent=2*Math.ceil(1.5*sigma);
        for(const pass of this.axes) {
            uniform(pass,'falloff',falloff);
            uniform(pass,'extent',extent);
            pass.queue_repaint();
        }
    }
}
export class SoftFocus extends Separable {
    constructor(actor){super(actor,Pass);}
    get radius(){return this.applied;}
    set radius(value) {
        this.applied=value;
        const weights=kernel(value);
        for(const pass of this.axes){
            weights.forEach((w,i)=>uniform(pass,names[i],w));
            pass.queue_repaint();
        }
    }
}
