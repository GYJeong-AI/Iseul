// SPDX-License-Identifier: GPL-3.0-or-later
// A deterministic XRGB client. Change the actual buffer format to ARGB
// without moving, changing window opacity or notifying the window manager.
#define _GNU_SOURCE
#include <errno.h>
#include <poll.h>
#include <stdint.h>
#include <stdlib.h>
#include <stdio.h>
#include <string.h>
#include <sys/mman.h>
#include <time.h>
#include <unistd.h>
#include <wayland-client.h>
#include "xdg-shell.h"

enum {W=624, H=402, BYTES=W*H*4};
struct state {
    struct wl_display *display;
    struct wl_compositor *compositor;
    struct wl_shm *shm;
    struct xdg_wm_base *base;
    struct wl_surface *surface;
    struct wl_buffer *frame[2];
    int drawn,done;
};
static int64_t ms(void){
    struct timespec ts;
    clock_gettime(CLOCK_MONOTONIC,&ts);
    return (int64_t)ts.tv_sec*1000+ts.tv_nsec/1000000;
}
static void registry(void *data,struct wl_registry *r,uint32_t name,const char *type,uint32_t version){
    struct state *s=data;
    (void)version;
    if(!strcmp(type,"wl_compositor"))s->compositor=wl_registry_bind(r,name,&wl_compositor_interface,1);
    if(!strcmp(type,"wl_shm"))s->shm=wl_registry_bind(r,name,&wl_shm_interface,1);
    if(!strcmp(type,"xdg_wm_base"))s->base=wl_registry_bind(r,name,&xdg_wm_base_interface,1);
}
static void removed(void *data,struct wl_registry *r,uint32_t name){
    (void)data;(void)r;(void)name;
}
static void ping(void *data,struct xdg_wm_base *base,uint32_t serial){
    (void)data;xdg_wm_base_pong(base,serial);
}
static void present(struct state *s,int change){
    wl_surface_attach(s->surface,s->frame[change],0,0);
    wl_surface_damage(s->surface,0,0,W,H);
    wl_surface_commit(s->surface);
    s->drawn++;
}
static void configure(void *data,struct xdg_surface *surface,uint32_t serial){
    struct state *s=data;
    xdg_surface_ack_configure(surface,serial);
    if(!s->drawn)present(s,0);
}
static void sizing(void *data,struct xdg_toplevel *t,int32_t w,int32_t h,struct wl_array *states){
    (void)data;(void)t;(void)w;(void)h;(void)states;
}
static void closing(void *data,struct xdg_toplevel *t){
    (void)t;((struct state *)data)->done=1;
}
int main(int argc,char **argv){
    const char *lab=getenv("DWN_LAB"),*socket=getenv("WAYLAND_DISPLAY"),*runtime=getenv("XDG_RUNTIME_DIR");
    if(argc!=2||!lab||!runtime||!socket||strncmp(lab,"/tmp/dwn-lab-",13)||strcmp(socket,"next-lab")
       ||strncmp(runtime,lab,strlen(lab))||strcmp(runtime+strlen(lab),"/runtime"))return 2;
    struct state s={0};
    s.display=wl_display_connect(NULL);
    if(!s.display)return 3;
    struct wl_registry *r=wl_display_get_registry(s.display);
    const struct wl_registry_listener reg={registry,removed};
    wl_registry_add_listener(r,&reg,&s);
    if(wl_display_roundtrip(s.display)<0||!s.compositor||!s.base||!s.shm)return 4;
    const struct xdg_wm_base_listener wm={ping};
    xdg_wm_base_add_listener(s.base,&wm,&s);
    int fd=memfd_create("dw-alpha",MFD_CLOEXEC);
    if(fd<0||ftruncate(fd,2*BYTES))return 5;
    uint32_t *pixels=mmap(NULL,2*BYTES,PROT_READ|PROT_WRITE,MAP_SHARED,fd,0);
    if(pixels==MAP_FAILED)return 6;
    struct wl_shm_pool *pool=wl_shm_create_pool(s.shm,fd,2*BYTES);
    for(int i=0;i<W*H;i++){
        pixels[i]=(i%W)/16%2 ? 0xff1971d4 : 0xfff1bf27;
        pixels[W*H+i]=0x5f091225;
    }
    s.frame[0]=wl_shm_pool_create_buffer(pool,0,W,H,W*4,WL_SHM_FORMAT_XRGB8888);
    s.frame[1]=wl_shm_pool_create_buffer(pool,BYTES,W,H,W*4,WL_SHM_FORMAT_ARGB8888);
    wl_shm_pool_destroy(pool);
    munmap(pixels,2*BYTES);
    close(fd);
    s.surface=wl_compositor_create_surface(s.compositor);
    struct xdg_surface *surface=xdg_wm_base_get_xdg_surface(s.base,s.surface);
    const struct xdg_surface_listener events={configure};
    xdg_surface_add_listener(surface,&events,&s);
    struct xdg_toplevel *toplevel=xdg_surface_get_toplevel(surface);
    const struct xdg_toplevel_listener listen={.configure=sizing,.close=closing};
    xdg_toplevel_add_listener(toplevel,&listen,&s);
    xdg_toplevel_set_title(toplevel,"Wayland buffer test");
    xdg_toplevel_set_app_id(toplevel,"org.dwn.Buffer");
    wl_surface_commit(s.surface);
    int64_t started=ms();
    while(!s.done && ms()-started<16000){
        if(wl_display_dispatch_pending(s.display)<0)break;
        if(s.drawn==1&&!strcmp(argv[1],"swap")&&ms()-started>=1900)present(&s,1);
        if(wl_display_flush(s.display)<0&&errno!=EAGAIN)break;
        struct pollfd p={.fd=wl_display_get_fd(s.display),.events=POLLIN};
        int ok=poll(&p,1,55);
        if(ok>0&&wl_display_dispatch(s.display)<0)break;
    }
    xdg_toplevel_destroy(toplevel);
    xdg_surface_destroy(surface);
    wl_surface_destroy(s.surface);
    wl_buffer_destroy(s.frame[0]);
    wl_buffer_destroy(s.frame[1]);
    xdg_wm_base_destroy(s.base);
    wl_shm_destroy(s.shm);
    wl_compositor_destroy(s.compositor);
    wl_registry_destroy(r);
    wl_display_disconnect(s.display);
    return s.done?0:7;
}
