/* GPL-3.0-or-later. ABI boundary only. Rust owns pacing, bounds, IPC and lifetime. */
#include <gst/app/gstappsink.h>
#include <gst/video/video.h>
#include <stdint.h>
#include <stdio.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

typedef struct {
    GstElement *player;
    GstBus *bus;
    GstAppSink *sink;
    GstSample *sample;
    GstVideoFrame frame;
    gboolean mapped;
} Player;

typedef struct {
    const uint8_t *pixels;
    size_t length;
    int width, height, stride;
} Plane;

void *dw_map(int fd, size_t len) {
    struct stat st;
    if (fstat(fd, &st) || !S_ISREG(st.st_mode) || st.st_size != (off_t)len ||
        st.st_uid != getuid() || (st.st_mode & 077) || st.st_nlink != 1)
        return NULL;
    void *mem = mmap(NULL, len, PROT_READ | PROT_WRITE, MAP_SHARED, fd, 0);
    return mem == MAP_FAILED ? NULL : mem;
}
void dw_unmap(void *ptr, size_t len) { munmap(ptr, len); }

static void release_frame(Player *p) {
    if (p->mapped) {
        gst_video_frame_unmap(&p->frame);
        p->mapped = FALSE;
    }
    if (p->sample) {
        gst_sample_unref(p->sample);
        p->sample = NULL;
    }
}

void dw_close(Player *p) {
    if (!p) return;
    release_frame(p);
    if (p->player) gst_element_set_state(p->player, GST_STATE_NULL);
    if (p->bus) gst_object_unref(p->bus);
    if (p->sink) gst_object_unref(p->sink);
    if (p->player) gst_object_unref(p->player);
    g_free(p);
}

static void inspect_decoder(GstBin *bin, GstBin *sub, GstElement *e, gpointer data) {
    (void)bin; (void)sub; (void)data;
    GstElementFactory *f = gst_element_get_factory(e);
    if (f && gst_element_factory_list_is_type(f, GST_ELEMENT_FACTORY_TYPE_DECODER |
            GST_ELEMENT_FACTORY_TYPE_MEDIA_VIDEO))
        fprintf(stderr, "video-decoder=%s\n", GST_OBJECT_NAME(f));
}

// At 15 Hz WebM timestamps can be 0, 67, 133, 200 ms. A strict
// drop-only videorate then skips 133 ms. Bound the cadence before scaling,
// allow one timestamp tick of rounding, preserve VFR gaps and never invent
// duplicates. The pad's stream lock serializes buffers and segment events.
typedef struct {
    unsigned fps;
    GstClockTime base, next, last;
} Gate;

static GstPadProbeReturn cadence(GstPad *pad, GstPadProbeInfo *info, gpointer user) {
    (void)pad;
    Gate *g = user;
    if (GST_PAD_PROBE_INFO_TYPE(info) & GST_PAD_PROBE_TYPE_EVENT_DOWNSTREAM) {
        if (GST_EVENT_TYPE(GST_PAD_PROBE_INFO_EVENT(info)) == GST_EVENT_SEGMENT)
            g->base = GST_CLOCK_TIME_NONE;
        return GST_PAD_PROBE_OK;
    }
    GstBuffer *b = GST_PAD_PROBE_INFO_BUFFER(info);
    GstClockTime pts = GST_BUFFER_PTS(b);
    if (!GST_CLOCK_TIME_IS_VALID(pts)) return GST_PAD_PROBE_OK;
    if (!GST_CLOCK_TIME_IS_VALID(g->base) || GST_BUFFER_IS_DISCONT(b) ||
        pts < g->last || pts - g->last > GST_SECOND) {
        g->base = g->last = pts;
        g->next = 0;
    }
    g->last = pts;
    const GstClockTime elapsed = pts - g->base + GST_MSECOND;
    if (elapsed < g->next) return GST_PAD_PROBE_DROP;
    guint64 tick = gst_util_uint64_scale(elapsed, g->fps, GST_SECOND);
    g->next = gst_util_uint64_scale(tick + 1, GST_SECOND, g->fps);
    return GST_PAD_PROBE_OK;
}

// The only string interpolated in the pipeline is a bounded number.
// Never parse a user-controlled filename as a pipeline description.
Player *dw_open(const char *path, int fps, int width, int muted, int inspect) {
    GError *err = NULL;
    const int priority = nice(5);
    (void)priority; // best effort on restricted schedulers
    if (!gst_init_check(NULL, NULL, &err)) {
        fprintf(stderr, "%s\n", err ? err->message : "GStreamer unavailable");
        g_clear_error(&err);
        return NULL;
    }
    Player *p = g_new0(Player, 1);
    char *uri = gst_filename_to_uri(path, &err);
    if (!uri) goto failed;
    p->player = gst_element_factory_make("playbin", NULL);
    if (!p->player) goto failed;
    gst_object_ref_sink(p->player);
    p->bus = gst_element_get_bus(p->player);
    if (inspect)
        g_signal_connect(p->player, "deep-element-added", G_CALLBACK(inspect_decoder), NULL);
    char *spec = g_strdup_printf(
        "videoscale name=scale ! videoconvert ! "
        "video/x-raw,format=RGBA,width=[1,%d],height=[1,2160],"
        "pixel-aspect-ratio=1/1 ! "
        "appsink name=frames sync=true max-buffers=1 emit-signals=false "
        "enable-last-sample=false wait-on-eos=false", width);
    GstElement *video = gst_parse_bin_from_description(spec, TRUE, &err);
    g_free(spec);
    if (video) gst_object_ref_sink(video);
    if (!video || err) {
        if (video) gst_object_unref(video);
        goto failed;
    }
    GstElement *scale = gst_bin_get_by_name(GST_BIN(video), "scale");
    GstPad *pad = scale ? gst_element_get_static_pad(scale, "sink") : NULL;
    if (scale) gst_object_unref(scale);
    if (!pad) { gst_object_unref(video); goto failed; }
    Gate *gate = g_new0(Gate, 1);
    gate->base = GST_CLOCK_TIME_NONE;
    gate->fps = fps;
    gst_pad_add_probe(pad, GST_PAD_PROBE_TYPE_BUFFER | GST_PAD_PROBE_TYPE_EVENT_DOWNSTREAM,
        cadence, gate, g_free);
    gst_object_unref(pad);
    p->sink = GST_APP_SINK(gst_bin_get_by_name(GST_BIN(video), "frames"));
    g_object_set(p->player, "uri", uri, "video-sink", video, NULL);
    gst_object_unref(video);
    if (!p->sink) goto failed;
    // Property added in 1.28. Do not introduce an ELF dependency on it.
    if (g_object_class_find_property(G_OBJECT_GET_CLASS(p->sink), "leaky-type"))
        gst_util_set_object_arg(G_OBJECT(p->sink), "leaky-type", "downstream");
    else
        g_object_set(p->sink, "drop", TRUE, NULL);
    guint flags;
    g_object_get(p->player, "flags", &flags, NULL);
    flags &= ~4u; // no subtitles
    if (muted) {
        flags &= ~2u; // skip audio decoding entirely
        GstElement *silent = gst_element_factory_make("fakesink", NULL);
        if (!silent) goto failed;
        gst_object_ref_sink(silent);
        g_object_set(p->player, "audio-sink", silent, NULL);
        gst_object_unref(silent);
    }
    g_object_set(p->player, "flags", flags, "mute", muted, NULL);
    if (gst_element_set_state(p->player, GST_STATE_PLAYING) == GST_STATE_CHANGE_FAILURE)
        goto failed;
    g_free(uri);
    return p;
failed:
    if (err) fprintf(stderr, "GStreamer: %s\n", err->message);
    g_clear_error(&err);
    g_free(uri);
    dw_close(p);
    return NULL;
}

int dw_rewind(Player *p) {
    release_frame(p);
    return gst_element_seek_simple(p->player, GST_FORMAT_TIME,
        GST_SEEK_FLAG_FLUSH | GST_SEEK_FLAG_KEY_UNIT, 0);
}

// The returned plane remains borrowed until the next call, seek, or close.
int dw_next(Player *p, Plane *out) {
    release_frame(p);
    p->sample = gst_app_sink_try_pull_sample(p->sink, 250 * GST_MSECOND);
    if (!p->sample) {
        GstMessage *m = gst_bus_pop_filtered(p->bus, GST_MESSAGE_ERROR | GST_MESSAGE_EOS);
        if (!m) return 2;
        gboolean eos = GST_MESSAGE_TYPE(m) == GST_MESSAGE_EOS;
        if (!eos) {
            GError *err = NULL;
            gst_message_parse_error(m, &err, NULL);
            if (err) fprintf(stderr, "GStreamer: %s\n", err->message);
            g_clear_error(&err);
        }
        gst_message_unref(m);
        return eos ? 0 : -1;
    }
    GstVideoInfo info;
    GstCaps *caps = gst_sample_get_caps(p->sample);
    GstBuffer *buf = gst_sample_get_buffer(p->sample);
    if (!caps || !buf || !gst_video_info_from_caps(&info, caps) ||
        GST_VIDEO_INFO_FORMAT(&info) != GST_VIDEO_FORMAT_RGBA ||
        !gst_video_frame_map(&p->frame, &info, buf, GST_MAP_READ)) return -1;
    p->mapped = TRUE;
    GstMapInfo *map = &p->frame.map[0];
    const uint8_t *pixels = GST_VIDEO_FRAME_PLANE_DATA(&p->frame, 0);
    uintptr_t skipped = (uintptr_t)pixels - (uintptr_t)map->data;
    if (!pixels || !map->data || skipped >= map->size) return -1;
    *out = (Plane){pixels, map->size - skipped, GST_VIDEO_FRAME_WIDTH(&p->frame),
        GST_VIDEO_FRAME_HEIGHT(&p->frame), GST_VIDEO_FRAME_PLANE_STRIDE(&p->frame, 0)};
    return 1;
}
