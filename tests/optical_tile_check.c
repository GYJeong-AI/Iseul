/* Standalone native workspace lifetime check. Build in a private test directory:
 * cc -O1 -g -fsanitize=address,undefined,float-cast-overflow -fno-omit-frame-pointer \
 *    tests/optical_tile_check.c studio/optics.c -lm -o check && ./check */
#include <assert.h>
#include <stdio.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>

size_t dwn_tile_size(int,int);
int dwn_render_cached(uint32_t*,int,int,int,int,int,int,int,
                      float,float,float,float,float,float,int,int,int,uint32_t*,size_t);
int dwn_render(uint32_t*,int,int,int,int,int,int,int,
               float,float,float,float,float,float,int,int,int);

int main(void) {
    const int sizes[][2]={{1,1},{1,512},{900,1},{3,400},{512,3},{7,7},
                          {166,33},{299,89},{65,78},{100,300},{181,121},{161,99}};
    long count=0;
    for (size_t k=0;k<sizeof sizes/sizeof *sizes;k++) {
        const int w=sizes[k][0],h=sizes[k][1];
        const int W=w+4,H=h+6;
        const size_t cap=dwn_tile_size(w,h),len=(size_t)W*H*4;
        assert(cap>0);
        uint32_t *tile=calloc(1,cap);
        uint32_t *bg=malloc(len),*screen=malloc(len),*ref=malloc(len);
        assert(tile && bg && screen && ref);
        for(int i=0;i<W*H;i++) bg[i]=0xff000000u|(i*83593u&0xffffffu);
        for(int i=0;i<64;i++){
            float r=((i*7)%39)*.432135f,scale=k%2==0?.333f:1.25f;
            float blur=(i==8 || i==9)?512.f:(i>=23?0:3.f);
            if(i>=32)r=12.3f;
            float bend=i>=32?(float)(i%7)/3:(i>11?2:1);
            float tint=i>=48?(float)(i%9)/9:.11f;
            float alpha=i>=48?(float)(i%11)/11:.56f;
            if(i==17)bg[(H/2)*W+W/2]^=0x00ff0000;
            memcpy(screen,bg,len);
            memcpy(ref,bg,len);
            assert(dwn_render(ref,W,H,4*W,2,3,w,h,r,scale,bend,blur,tint,alpha,k%2,1,k%3));
            assert(!dwn_render_cached(screen,W,H,4*W,2,3,w,h,r,scale,bend,blur,tint,alpha,k%2,1,k%3,tile,cap-1));
            assert(!dwn_render_cached(screen,W,H,4*W,2,3,w,h,r,NAN,bend,blur,tint,alpha,k%2,1,k%3,tile,cap));
            assert(!memcmp(screen,bg,len));
            assert(dwn_render_cached(screen,W,H,4*W,2,3,w,h,r,scale,bend,blur,tint,alpha,k%2,1,k%3,tile,cap));
            assert(!memcmp(screen,ref,len));
            count++;
        }
        free(tile);
        free(screen);
        free(bg);
        free(ref);
    }
    printf("%ld tiles, matching pixels and untouched rejected inputs\n",count);
    return EXIT_SUCCESS;
}
