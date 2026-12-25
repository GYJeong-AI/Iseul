/* Small CPU reference renderer for the settings window.
 * The compositor uses the corresponding Cogl shader. Premultiplied Cairo
 * ARGB32 surfaces here are flattened over an opaque wallpaper before sampling.
 */
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

static inline int clip(int v, int max) { return v < 0 ? 0 : v > max ? max : v; }
/* The validated range on our worker is finite. Use direct comparisons
 * for per-pixel clamps. Keep the model's rounding, square roots and powers. */
#ifdef DWN_REFERENCE
#define smaller fminf
#define larger fmaxf
#else
static inline float smaller(float a,float b) {return a<b?a:b;}
static inline float larger(float a,float b) {return a>b?a:b;}
#endif
static inline float unit(float x) { return larger(0, smaller(1, x)); }
static inline float smooth(float v) { float x=unit(v); return x*x*(3-2*x); }

/* Convert a worker-owned, straight RGBA packet to Cairo's native-endian
 * premultiplied ARGB32. No second full frame or GTK object is required. */
int dwn_premultiply(uint8_t *p, size_t size) {
    if (!p || !size || size%4 || size>3840u*2160u*4u) return 0;
    for (size_t i=0; i<size; i+=4) {
        unsigned a=p[i+3],r=p[i],g=p[i+1],b=p[i+2];
        if (a!=255) {
            r=(r*a+127)/255;
            g=(g*a+127)/255;
            b=(b*a+127)/255;
        }
        uint32_t pixel=(a<<24)|(r<<16)|(g<<8)|b;
        memcpy(p+i,&pixel,sizeof pixel);
    }
    return 1;
}

static void pass(const uint8_t *src, uint8_t *dst, int lines, int count,
                 int across, int along, int radius) {
    const int n = 2*radius+1;
    /* Rounded reciprocal is exact for this integral domain. n <= 473,
     * numerator <= 255*n + n/2, so the product error is less than 1/n.
     * Keep the same rounded channel values in all four blur passes. */
#ifndef DWN_REFERENCE
    const uint64_t reciprocal=1+UINT32_MAX/(uint64_t)n;
#endif
    for(int line=0; line<lines; ++line){
        const uint8_t *p=src+line*across;
        uint8_t *out=dst+line*across;
        int sums[4]={0};
        for(int i=-radius;i<=radius;++i) {
            const uint8_t *v=p+clip(i,count-1)*along;
            for(int c=0;c<4;c++) sums[c]+=v[c];
        }
        for(int i=0;i<count;++i) {
            const uint8_t *left=p+clip(i-radius,count-1)*along;
            const uint8_t *right=p+clip(i+radius+1,count-1)*along;
            for(int c=0;c<4;c++) {
#ifdef DWN_REFERENCE
                out[i*along+c]=(uint8_t)((sums[c]+n/2)/n);
#else
                out[i*along+c]=(uint8_t)(((sums[c]+n/2)*reciprocal)>>32);
#endif
                sums[c]+=right[c]-left[c];
            }
        }
    }
}

/* One optional scratch tile per layer, owned by the serial preview worker.
 * Never use a digest to decide pixel equality: an earlier plate or its text
 * can overlap this one, and changes there must affect the next blur. */
struct PlateKey {
    int width,height,kernel,dark,liquid,reading,mapped;
    float radius,scale,bend,tint,alpha;
};

/* Perpendicular displacement, glare, text separation and edge coverage
 * depend only on the shape. Reuse these when the background, tint or
 * strength changes. Keep at most two more ARGB planes. Excess edge
 * pixels on very narrow cards always use the original calculation. */
struct Field {float x,y,glow,center,coverage;};
_Static_assert(_Alignof(struct Field)<=_Alignof(uint32_t),"field alignment");

static size_t edge_slots(size_t pixels) {
    return 2*pixels*sizeof(uint32_t)/sizeof(struct Field);
}

_Static_assert(sizeof(struct PlateKey)%sizeof(uint32_t)==0,"tile planes must be aligned");

size_t dwn_tile_size(int width, int height) {
    if (width<1 || height<1 || width>16384 || height>16384) return 0;
    size_t pixels=(size_t)width*height;
    if(pixels>12u*1024*1024/(3*sizeof(uint32_t))) return 0;
    size_t n=sizeof(struct PlateKey)+3*pixels*sizeof(uint32_t)+edge_slots(pixels)*sizeof(struct Field);
    return n>12u*1024*1024 ? 0 : n;
}

static int same_sides(float r, float old, float band) {
    /* On a straight side the signed distance is -edge, regardless of
     * corner radius. Check cancellation in the renderer's actual float
     * precision too. A sub-ulp change can alter a rounded sample index. */
    for (float edge=.5f; edge<=band+1; edge+=1) {
        if ((r-edge)-r!=(old-edge)-old) return 0;
    }
    return 1;
}

/* All uses end in a non-negative, bounded index or colour. Rounding
 * the fractional remainder avoids both a library call and the half-ulp
 * error from an unconditional +0.5f for values just below one half. */
static inline int nearest(float v, int last) {
#ifdef DWN_REFERENCE
    return clip((int)roundf(v),last);
#else
    v=smaller(last,larger(0,v));
    int i=(int)v;
    return i+(v-i>=.5f);
#endif
}

static inline uint32_t read_tint(uint32_t under,uint32_t sample,
        float mix,float glow,float center,float tint,int dark,int liquid,int reading) {
    /* Same roll-off as the stage shader. Operating on the
     * plate here leaves the Pango foreground at native resolution. */
    const float a=liquid?tint:larger(.36f,tint);
    const uint32_t veil=liquid?(dark?0x0c1524:0xf9fcff):(dark?0x141d2e:0xf5f9ff);
    float c[3];
    for(int i=0;i<3;i++) {
        float v=(sample>>(8*i))&255;
        v=v+(255-v)*glow;
        c[i]=(v+(((veil>>(8*i))&255)-v)*a)/255;
    }
    float offset=0,gain=1;
    if(liquid && reading>1) {
        float luma=.2126f*c[2]+.7152f*c[1]+.0722f*c[0];
        if(dark) {
            for(int i=0;i<3;i++)
                c[i]=unit(c[i]+.19f*center*(c[i]-luma));
            float rms=sqrtf(.2126f*c[2]*c[2]+.7152f*c[1]*c[1]+.0722f*c[0]*c[0]);
            gain-=center*(.571f-.211f*(1-rms));
        } else {
            const float g=.457f+.404f*luma;
            const float peak=larger(c[0],larger(c[1],c[2]));
            const float extra=smaller(.31f,g*(1-peak)/larger(.0001f,peak-luma));
            offset=center*(1-g-extra*luma);
            gain+=center*(g-1+extra);
        }
    } else if(dark) {
        float rms=sqrtf(.2126f*c[2]*c[2]+.7152f*c[1]*c[1]+.0722f*c[0]*c[0]);
        float u=larger(0,rms-.345f);
        gain-=center*u*u/((u+.072f)*larger(.345f,rms));
    } else {
        float level=.2126f*c[2]+.7152f*c[1]+.0722f*c[0];
        float u=larger(0,.65f-level);
        offset=center*u*u/((u+.118f)*larger(.35f,1-level));
        gain-=offset;
    }
    uint32_t rgb=0xff000000;
    for(int i=0;i<3;i++) {
        float v=(c[i]*gain+offset)*255;
        rgb|=(uint32_t)nearest(v*mix+((under>>(8*i))&255)*(1-mix),255)<<(8*i);
    }
    return rgb;
}

#ifndef DWN_REFERENCE
/* Keep the two straight-line loops separate from the outer scan.
 * Inlining here prevents GCC from vectorizing their colour arithmetic. */
#if defined(__GNUC__)
__attribute__((noinline))
#endif
static void fill_flat(uint32_t *restrict out,const uint32_t *restrict source,int width,
                      float alpha,float tint,int dark) {
    if(dark) {
        for(int x=0;x<width;x++)
            out[x]=read_tint(out[x],source[x],alpha,0,1,tint,1,1,2);
    } else {
        for(int x=0;x<width;x++)
            out[x]=read_tint(out[x],source[x],alpha,0,1,tint,0,1,2);
    }
}
#endif

int dwn_render_cached(uint32_t *pixels,int w,int h,int stride,int left,int top,int width,int height,
               float radius,float scale,float bend,float blur,float tint,float alpha,int dark,int liquid,int reading,
               uint32_t *tile, size_t capacity) {
    if(!pixels || w<1 || h<1 || w>16384 || h>16384 || stride!=w*4 ||
       left<0 || top<0 || width<1 || height<1 || width>w-left || height>h-top ||
       !isfinite(radius+scale+bend+blur+tint+alpha) || scale<=0 || scale>16 ||
       blur<0 || blur>512 || alpha<0 || alpha>1 || tint<0 || tint>1 || bend<0 || bend>2)
        return 0;
    size_t size=(size_t)width*height*4;
    if(size>96*1024*1024) return 0;
    const int kernel=(int)roundf(blur*0.46f);
    const float r=larger(0,smaller(radius,smaller(width,height)*.5f));
    struct PlateKey next={width,height,kernel,dark,liquid,reading,0,r,scale,bend,tint,alpha};
    struct PlateKey prev={0};
    uint32_t *raw=NULL,*shaded=NULL,*source;
    struct Field *field=NULL;
    int match=0;
    if(tile) {
        size_t needed=dwn_tile_size(width,height);
        if(!needed || capacity<needed || (uintptr_t)tile % _Alignof(uint32_t)) return 0;
        const uintptr_t start=(uintptr_t)pixels, scratch=(uintptr_t)tile;
        if(scratch>=start ? scratch-start<(size_t)stride*h : start-scratch<needed) return 0;
        memcpy(&prev,tile,sizeof prev);
        raw=tile+sizeof prev/sizeof *tile;
        source=raw+width*height;
        shaded=source+width*height;
        field=(struct Field *)(shaded+width*height);
        match=prev.width==width && prev.height==height && prev.kernel==kernel &&
            prev.radius>=0 && prev.radius<=smaller(width,height)*.5f;
        for(int y=0;match && y<height;y++)
            match=!memcmp(raw+y*width,pixels+(y+top)*w+left,width*4);
    } else {
        source=malloc(size);
        if(!source) return 0;
    }
    if(!match) {
        for(int y=0;y<height;y++)
            memcpy(source+y*width,pixels+(y+top)*w+left,width*4);
        if(tile) {
            memset(tile,0,sizeof prev);
            memcpy(raw,source,size);
        }
    }
    if(!match && kernel>0) {
        uint8_t *tmp=malloc(size);
        if(!tmp) { if(!tile) free(source); return 0; }
        for(int i=0;i<2;i++) {
            pass((uint8_t*)source,tmp,height,width,width*4,4,kernel);
            pass(tmp,(uint8_t*)source,width,height,4,width*4,kernel);
        }
        free(tmp);
    }
    float band=larger(2,smaller(smaller(width,height)*.2f,8*scale));
    /* Far from every rounded edge the normal, glint and mask are
     * constant. Do not evaluate the distance field for those pixels. */
    const float dome=smaller(1.50f*band,0.17f*smaller(width,height));
#ifndef DWN_REFERENCE
    const int edge=(int)ceilf(band)+1,inner=(int)ceilf(larger(band,r))+1;
#endif
    /* Reuse the interior for radius or refraction changes. Reuse straight
     * sides as well when only the curved corners actually changed. */
    const int reuse=match && prev.dark==dark && prev.liquid==liquid && prev.reading==reading &&
        prev.scale==scale && prev.tint==tint && prev.alpha==alpha;
    if(reuse && prev.bend==bend && prev.radius==r) {
        for(int y=0;y<height;y++)
            memcpy(pixels+(top+y)*w+left,shaded+y*width,width*4);
        return 1;
    }
    const int corners=reuse && prev.radius!=r;
    const int margin=corners ? (int)ceilf(larger(band,larger(r,prev.radius)))+1 : 0;
    const int straight=corners && prev.bend==bend && same_sides(r,prev.radius,band);
    const int geometry=field && prev.mapped && prev.width==width && prev.height==height &&
        prev.liquid==liquid && prev.reading==reading && prev.scale==scale && prev.radius==r;
    /* No partial map can outlive a radius change. An uncached pass that
     * visits only the corners must not mark skipped entries as valid. */
    next.mapped=field && !corners;
    size_t edge_base=0;
    const size_t count=field ? edge_slots((size_t)width*height) : 0;
    for(int y=0;y<height;y++) {
        int from=0,skip=0;
        if(corners) {
            const int end=y<margin || y>=height-margin;
            from=straight && !end ? 0 : margin;
            if(straight || !end) skip=width>2*from ? width-2*from : 0;
        }
        /* Skip the flat centre in the field index even if this row is
         * being repainted. Neither the choice of colour nor the amount
         * of reusable shading may change the map layout. */
#ifdef DWN_REFERENCE
        const int pad=width;
#else
        const int pad=y<edge || y>=height-edge ? width :
                      y<inner || y>=height-inner ? inner : edge;
        /* The strip has at least one axis outside the corner quadrant
         * and both edges beyond the optical band. */
        if(!corners && width>2*pad && (reuse || (liquid && reading>1))) {
            from=pad;
            skip=width-2*pad;
            if(!reuse)fill_flat(pixels+(top+y)*w+left+from,source+y*width+from,skip,alpha,tint,dark);
        }
#endif
        const int middle=width>2*pad ? width-2*pad : 0;
        const size_t row=edge_base;
        edge_base+=width-middle;
        if(reuse && skip) memcpy(pixels+(top+y)*w+left+from,shaded+y*width+from,skip*4);
        for(int i=0;i<width-skip;i++) {
            int x=i<from ? i : i+skip;
            int sx=x,sy=y;
            float glow=0,mix=alpha,center=1;
            if(x<pad || x>=width-pad) {
                const size_t index=row+(x<pad ? x : x-middle);
                float ox=0,oy=0,coverage;
                if(geometry && index<count) {
                    const struct Field *hit=field+index;
                    coverage=hit->coverage;
                    if(coverage<0)continue;
                    center=hit->center;glow=hit->glow;
                    ox=hit->x;oy=hit->y;
                } else {
                    float dx=x+.5f-width*.5f, dy=y+.5f-height*.5f;
                    float qx=fabsf(dx)-width*.5f+r, qy=fabsf(dy)-height*.5f+r;
                    float ax=larger(0,qx), ay=larger(0,qy);
                    float len=sqrtf(ax*ax+ay*ay);
                    float sd=len+smaller(larger(qx,qy),0)-r;
                    if(sd>=.35f) {
                        if(index<count && next.mapped)field[index].coverage=-1;
                        continue;
                    }
                    coverage=1-smooth((sd+.85f)/1.20f);
                    if(reading) center=smooth(-sd/smaller(band,4*scale));
                    if(liquid && sd>-band) {
                        float nx=copysignf(len>.001f?ax/len:(float)(qx>qy),dx);
                        float ny=copysignf(len>.001f?ay/len:(float)(qx<=qy),dy);
                        float f=smooth(1+sd/band), slope=.96f*f*f, ci=sqrtf(1-slope*slope);
                        float normal=sqrtf(1-.680272f*.680272f*slope*slope)-.680272f*ci;
                        float depth=normal*slope*band*1.55f/larger(.45f,.680272f+ci*normal);
                        float rx=dx/sqrtf(dx*dx+3.6f*dome*dome), ry=dy/sqrtf(dy*dy+3.6f*dome*dome);
                        ox=depth*nx+rx*(1-nx*nx)*dome*f*f;
                        oy=depth*ny+ry*(1-ny*ny)*dome*f*f;
                        float dot=nx*(-.58f)+ny*(-.82f);
                        float glint=.12f+.81f*powf(larger(0,dot),3)+.36f*powf(larger(0,-dot),4);
                        float lip=1-smooth(fabsf(sd+1.25f*scale)/(1.1f*scale));
                        glow=glint*(lip*.46f+(.036f+.964f*powf(1-ci,5))*f);
                    }
                    if(index<count && next.mapped)field[index]=(struct Field){ox,oy,glow,center,coverage};
                }
                mix=alpha*coverage;
                sx=nearest(x-bend*ox,width-1);
                sy=nearest(y-bend*oy,height-1);
            }
            uint32_t sample=source[sy*width+sx], *out=pixels+(top+y)*w+left+x;
            if(reading) {
                *out=read_tint(*out,sample,mix,glow,center,tint,dark,liquid,reading);
                continue;
            }
            float lum=(.2126f*((sample>>16)&255)+.7152f*((sample>>8)&255)+.0722f*(sample&255))/255;
            float a=liquid?smaller(.92f,tint+.73f*larger(0,dark?lum-.32f:.59f-lum)):larger(.36f,tint);
            uint32_t veil=dark?0x0c1524:0xf9fcff;
            uint32_t rgb=0xff000000;
            for(int i=0;i<=16;i+=8) {
                float v=(sample>>i)&255;
                v=v+(255-v)*glow;
                v=v+(((veil>>i)&255)-v)*a;
                rgb|=(uint32_t)nearest(v*mix+((*out>>i)&255)*(1-mix),255)<<i;
            }
            *out=rgb;
        }
    }
    if(tile) {
        for(int y=0;y<height;y++)
            memcpy(shaded+y*width,pixels+(top+y)*w+left,width*4);
        memcpy(tile,&next,sizeof next);
    } else free(source);
    return 1;
}

int dwn_render(uint32_t *pixels,int w,int h,int stride,int left,int top,int width,int height,
               float radius,float scale,float bend,float blur,float tint,float alpha,int dark,int liquid,int reading) {
    return dwn_render_cached(pixels,w,h,stride,left,top,width,height,radius,scale,bend,blur,tint,alpha,
                             dark,liquid,reading,NULL,0);
}

/* Refract a transient foreground layer containing only the segment labels.
 * Read-only source and retained output have separate premultiplied buffers.
 * The labels return to their native GTK render nodes at rest. */
int dwn_loupe(const uint32_t *src,uint32_t *dst,int w,int h,int stride,
              float left,float top,float width,float height,float scale,float lift) {
    if(!src || !dst || src==dst || w<1 || w>8192 || h<1 || h>1024 || stride!=w*4 ||
       !isfinite(left+top+width+height+scale+lift) || width<1 || height<1 ||
       width>w*2 || height>h*2 || fabsf(left)>2*w || fabsf(top)>2*h ||
       scale<=0 || scale>16 || lift<0 || lift>1)
        return 0;
    size_t n=(size_t)stride*h;
    memcpy(dst,src,n);
    if(lift<.001f) return 1;
    float r=fminf(11*scale,fminf(width,height)*.5f);
    float band=fminf(10*scale,r);
    int x0=clip((int)left,w),x1=clip((int)(left+width+1),w);
    int y0=clip((int)top,h),y1=clip((int)(top+height+1),h);
    for(int y=y0;y<y1;y++) for(int x=x0;x<x1;x++) {
        float dx=x+.5f-left-width*.5f,dy=y+.5f-top-height*.5f;
        float qx=fabsf(dx)-width*.5f+r,qy=fabsf(dy)-height*.5f+r;
        float ax=fmaxf(0,qx),ay=fmaxf(0,qy);
        float len=sqrtf(ax*ax+ay*ay),sd=len+fminf(0,fmaxf(qx,qy))-r;
        if(sd>=0) continue;
        float f=smooth(1+sd/band);
        float slope=.90f*f*f, ci=sqrtf(1-slope*slope);
        float ref=sqrtf(1-.680272f*.680272f*slope*slope)-.680272f*ci;
        float d=(ref*slope*band*.89f)/(.680272f+ci*ref);
        float edge=lift*smooth(-sd/(1.2f*scale));
        float nx=copysignf(len>.001f?ax/len:(float)(qx>qy),dx);
        float ny=copysignf(len>.001f?ay/len:(float)(qy>=qx),dy);
        float sx=fminf(w-1,fmaxf(0,x-edge*(d*nx+.026f*dx)));
        float sy=fminf(h-1,fmaxf(0,y-edge*(d*ny+.026f*dy)));
        int xi=(int)sx,yi=(int)sy;
        int xn=clip(xi+1,w-1),yn=clip(yi+1,h-1);
        float fx=sx-xi,fy=sy-yi;
        uint32_t a=src[yi*w+xi],b=src[yi*w+xn],c=src[yn*w+xi],e=src[yn*w+xn];
        uint32_t pixel=0;
        for(int k=0;k<=24;k+=8) {
            float u=(1-fx)*((a>>k)&255)+fx*((b>>k)&255);
            float v=(1-fx)*((c>>k)&255)+fx*((e>>k)&255);
            pixel|=(uint32_t)clip((int)(.5f+u+(v-u)*fy),255)<<k;
        }
        dst[y*w+x]=pixel;
    }
    return 1;
}

/* LCD text cannot be factored into one alpha for R, G and B. The same
 * foreground recorded over black and white yields its per-channel slope.
 * Input and output are native Cairo ARGB32, over an opaque background. */
int dwn_ink(uint32_t *image,int w,int h,int stride,int x,int y,
            const uint32_t *black,const uint32_t *white,int width,int height,int pitch) {
    if(!image || !black || !white || w<1 || h<1 || w>16384 || h>16384 ||
       stride!=w*4 || x<0 || y<0 || width<1 || height<1 ||
       width>w-x || height>h-y || pitch!=width*4)return 0;
    for(int j=0;j<height;j++) {
        uint32_t *row=image+(y+j)*w+x;
        for(int i=0;i<width;i++) {
            const uint32_t dark=black[j*width+i],light=white[j*width+i];
            if(dark==0xff000000u && light==0xffffffffu)continue;
            if(dark==light){row[i]=dark;continue;}
            const uint32_t base=row[i];
            uint32_t out=0xff000000u;
            for(int channel=0;channel<=16;channel+=8) {
                const unsigned lo=(dark>>channel)&255u,hi=(light>>channel)&255u;
                const unsigned value=lo+(((base>>channel)&255u)*(hi>lo?hi-lo:0)+127)/255;
                out|=value<<channel;
            }
            row[i]=out;
        }
    }
    return 1;
}
