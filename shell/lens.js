import Cogl from 'gi://Cogl';
import Clutter from 'gi://Clutter';
import GObject from 'gi://GObject';
import Shell from 'gi://Shell';

// All distances are in stage units. The source is premultiplied. A slide
// translates the lookup within one cached texture, never the clipping path.
const uniforms = `
uniform float lensW;
uniform float lensH;
uniform float tileW;
uniform float tileH;
uniform float originX;
uniform float originY;
uniform float inset;
uniform float corner;
uniform float strength;
uniform float zoom;
uniform float excitation;
uniform float lightX;
uniform float lightY;
uniform float polarity;
uniform float reading;
uniform float optical;
uniform float tint;
uniform float softness;

// Keep a moving plate in the single texture lookup pass. A 1:2:1 tent on
// both axes approximates a small Gaussian without a second framebuffer.
// Clamp taps inside the unpadded scene, including the cached slide tile.
vec4 dwnFocus(sampler2D scene, vec2 p, vec2 atlas) {
    if (softness < 0.001) return texture2D(scene,p);
    vec2 lo = vec2(inset+0.5)/atlas;
    vec2 hi = (vec2(tileW,tileH)+inset-0.5)/atlas;
    vec2 left = max(lo, p-softness/atlas);
    vec2 right = min(hi, p+softness/atlas);
    vec4 c = texture2D(scene, p) * 4.0;
    c += (texture2D(scene,vec2(left.x,p.y))+texture2D(scene,vec2(right.x,p.y))+
        texture2D(scene,vec2(p.x,left.y))+texture2D(scene,vec2(p.x,right.y)))*2.0;
    c += texture2D(scene,left)+texture2D(scene,right)+
        texture2D(scene,vec2(left.x,right.y))+texture2D(scene,vec2(right.x,left.y));
    return c*0.0625;
}
`;
const fragment=`
vec2 uv = cogl_tex_coord.xy;
vec2 extent = vec2(lensW,lensH);
vec2 atlas = vec2(tileW,tileH) + 1.5 * inset;
vec2 local = uv * atlas - vec2(inset);
vec2 d = local - 0.5 * extent;
vec2 sampleUV = uv + vec2(originX,originY) / atlas;
float r = min(corner, min(extent.x,extent.y)*0.5);
float band = clamp(min(extent.x,extent.y)*0.20,2.0,8.0*zoom);
vec2 q = abs(d) - extent*0.5 + vec2(r);
vec2 arc = max(q, vec2(0.0));
float radiusAtPixel = length(arc);
float sd = radiusAtPixel + min(max(q.x,q.y),0.0) - r;
float coverage = 1.0 - smoothstep(-0.85,0.35,sd);
vec4 color;
if (coverage < 0.0001) {
    color=vec4(0.0);
} else if (optical < 0.5 || sd < -band) {
    color=dwnFocus(cogl_sampler,sampleUV,atlas);
} else {
    vec2 edge = q.x > q.y ? vec2(1.0,0.0) : vec2(0.0,1.0);
    vec2 n = sign(d) * (radiusAtPixel>0.001 ? arc/radiusAtPixel : edge);
    float f = smoothstep(-band, 0.0, sd);
    float slope = 0.96 * f*f;
    float cosI = sqrt(max(0.0,1.0-slope*slope));
    // Air to glass, eta = 1 / 1.47. Project through a finite slab.
    vec3 ray = refract(vec3(0.0,0.0,-1.0), vec3(n*slope,cosI), 0.680272);
    vec2 bend = ray.xy * (band * 1.55 / max(0.45,-ray.z));
    // A shallow dome brings the rim towards the optical centre. Snell's
    // normal alone cannot bend vertical stripes at a horizontal edge.
    // Keep the tangential contribution bounded and fade it out at the
    // seam with the flat face. The foreground is never sampled.
    float depth = min(1.50*band,0.17*min(extent.x,extent.y));
    vec2 radial = d * inversesqrt(d*d + vec2(3.6*depth*depth));
    vec2 tangent = (1.0 - n*n) * radial;
    vec2 shift = (bend - tangent*depth*f*f) * strength;
    vec2 hit = clamp(sampleUV + shift/atlas, 0.5/atlas, vec2(1.0)-0.5/atlas);
    color = dwnFocus(cogl_sampler,hit,atlas);
    if (slope>0.25 && strength>0.0) {
        vec2 spread = n * (0.30*zoom*slope*strength) / atlas;
        float dispersion = 1.0/(1.0+softness*softness);
        color.r = mix(color.r, min(color.a,texture2D(cogl_sampler,hit-spread).r),dispersion);
        color.b = mix(color.b, min(color.a,texture2D(cogl_sampler,hit+spread).b),dispersion);
    }
    float fresnel = 0.036 + 0.964 * pow(max(0.0,1.0-cosI),5.0);
    vec2 sun = normalize(vec2(-0.58,-0.82) + vec2(lightX,lightY)*excitation*0.52);
    float sunDot = dot(n,sun);
    float glint = 0.12 + 0.81*pow(max(0.0,sunDot),3.0) + 0.36*pow(max(0.0,-sunDot),4.0);
    float lip = 1.0 - smoothstep(0.0,1.1*zoom,abs(sd+1.25*zoom));
    float reflection = glint * (lip*(0.46+excitation*0.26) + fresnel*f);
    color.rgb = mix(color.rgb,vec3(color.a),min(0.85,reflection));
}
if (reading > 0.5 && coverage>0.0) {
    // Keep the rim clear. Roll off the interior's last few stops rather
    // than clamping it to a solid colour or blurring the foreground.
    vec3 weights=vec3(0.2126,0.7152,0.0722);
    vec3 pane=color.rgb/max(0.0001,color.a);
    vec3 veil=optical>0.5?
        mix(vec3(0.978,0.988,1.0),vec3(0.047,0.084,0.143),polarity):
        mix(vec3(245.,249.,255.),vec3(20.,29.,46.),polarity)/255.;
    pane=mix(pane,veil,optical>0.5?tint:max(.36,tint));
    float center=smoothstep(0.0, min(band,4.0*zoom), -sd);
    if (reading>1.5 && optical>.5) {
        // Keep a positive slope even in the brightest sky and darkest foliage.
        // Scale all channels together towards the same endpoint so this
        // compression cannot invert the hue or flatten the last stops.
        float luma=dot(pane,weights);
        if (polarity>.5) {
            pane=clamp(pane+.19*center*(pane-luma),0.,1.);
            float rms=sqrt(dot(pane*pane,weights));
            pane*=mix(1.,.429+.211*(1.-rms),center);
        } else {
            // A fixed white wash destroys colour. Compress luminance, then
            // recover chroma along the original hue without clipping the
            // brightest channel. The neutral minimum is safe for dark ink.
            float gain=.457+.404*luma;
            float peak=max(pane.r,max(pane.g,pane.b));
            float extra=min(.31,gain*(1.-peak)/max(.0001,peak-luma));
            pane=mix(pane,1.-gain+gain*pane+extra*(pane-luma),center);
        }
    } else if (polarity>.5) {
        // Weighted RMS catches saturated backgrounds missed by luma.
        float rms=sqrt(dot(pane*pane,weights));
        float u=max(0.0,rms-.345);
        pane*=1.-center*u*u/((u+.072)*max(.345,rms));
    } else {
        float y=dot(pane,weights);
        float u=max(0.0,.65-y);
        pane+=center*(vec3(1.)-pane)*u*u/((u+.118)*max(.35,1.-y));
    }
    color.rgb=pane*color.a;
} else if (optical > 0.5 && coverage>0.0) {
    // Keep the optical kernel independent of brightness. Separately correct
    // just the luminance range behind dark or light glyphs.
    float lum = dot(color.rgb,vec3(0.2126,0.7152,0.0722));
    float contrast = mix(max(0.0,0.59-lum),max(0.0,lum-0.32),polarity);
    vec3 veil = mix(vec3(0.978,0.988,1.0),vec3(0.047,0.084,0.143),polarity);
    color.rgb = mix(color.rgb,veil*color.a,clamp(tint + contrast*0.73,0.0,0.92));
}
cogl_texel = color * coverage;
`;

// Through 50, Shell lends us a per-layer texture lookup hook. In 51
// Clutter accepts a pipeline (fragment) snippet and uniforms by name. Only
// bindings and the inherited vertex tint differ. Keep the optical math shared.
const named=!Shell.GLSLEffect;
function applyUniforms(effect,params) {
    effect.cache ??= new Map();
    let dirty=false;
    for(const [key,value] of Object.entries(params)) {
        if(effect.cache.get(key)===value) continue;
        if(!Number.isFinite(value)) throw new Error('Non-finite lens uniform '+key);
        effect.set_uniform_float(named ? key : effect.get_uniform_location(key),1,[value]);
        effect.cache.set(key,value);
        dirty=true;
    }
    if(dirty) effect.queue_repaint();
}

export const Lens=GObject.registerClass(named?
    class DwnOpticalLens extends Clutter.ShaderEffect {
        vfunc_get_static_snippet() {
            const snippet=Cogl.Snippet.new(Cogl.SnippetHook.FRAGMENT,uniforms,null);
            snippet.set_replace(fragment.replaceAll('cogl_sampler','cogl_sampler0')
                .replace('cogl_tex_coord.xy','cogl_tex_coord0_in.xy')
                .replace('cogl_texel =','cogl_color_out = cogl_color_in *'));
            return snippet;
        }
        update(params) { applyUniforms(this,params); }
    } : class DwnOpticalLens extends Shell.GLSLEffect {
        vfunc_build_pipeline() {
            this.add_glsl_snippet(Cogl.SnippetHook.TEXTURE_LOOKUP,uniforms,fragment,true);
        }
        update(params) { applyUniforms(this,params); }
    });
