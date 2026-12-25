#!/usr/bin/env python3
"""Decode local wallpaper outside GNOME Shell; stdout is bounded DWF1 RGBA frames.

The pipe supplies backpressure. GStreamer retains only its newest queued sample;
GIF playback selects by elapsed time after each write, never builds a frame queue.
No network URI, shell interpolation, GTK window or audio output when muted.
"""

import argparse
import fcntl
import mmap
import os
from pathlib import Path
import signal
import struct
import sys
import time
from urllib.parse import unquote, urlsplit

import gi

gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, GLib

HEADER = struct.Struct("<4sIII")
FRAME_BUFFER = None
MAX_PIXELS = 8_294_400


def local_path(uri):
    parsed = urlsplit(uri)
    if parsed.scheme != "file" or parsed.netloc not in ("", "localhost"):
        raise ValueError("Select a local file; network media is not supported")
    path = Path(unquote(parsed.path))
    if not path.is_file():
        raise ValueError("Wallpaper file does not exist or is not a regular file")
    return path


def fit_size(width, height, limit, max_height=2160):
    if width <= 0 or height <= 0:
        raise ValueError("Invalid media dimensions")
    scale = min(1.0, limit / width, max_height / height,
                (MAX_PIXELS / (width * height)) ** 0.5)
    return max(1, int(width * scale)), max(1, int(height * scale))


def write_frame(width, height, pixels, stream=None):
    if not 0 < width * height <= MAX_PIXELS or len(pixels) != width * height * 4:
        raise ValueError("Invalid RGBA frame dimensions")
    out = stream or sys.stdout.buffer
    header = HEADER.pack(b"DWF1", width, height, len(pixels))
    if FRAME_BUFFER is not None and stream is None:
        FRAME_BUFFER[:len(pixels)] = pixels
        out.write(header)
    else:
        out.write(header)
        out.write(pixels)
    out.flush()
    if FRAME_BUFFER is not None and stream is None:
        if sys.stdin.buffer.read(1) != b'1':
            raise BrokenPipeError('Wallpaper consumer stopped')


def pixbuf_frame(pixbuf, limit, max_height=2160):
    width, height = fit_size(pixbuf.get_width(), pixbuf.get_height(), limit, max_height)
    if (width, height) != (pixbuf.get_width(), pixbuf.get_height()):
        pixbuf = pixbuf.scale_simple(width, height, GdkPixbuf.InterpType.BILINEAR)
    if not pixbuf.get_has_alpha():
        pixbuf = pixbuf.add_alpha(False, 0, 0, 0)
    pixels = pixbuf.get_pixels()
    stride = pixbuf.get_rowstride()
    if stride == width * 4 and len(pixels) == width * height * 4:
        return width, height, pixels
    packed = b"".join(pixels[y * stride:y * stride + width * 4] for y in range(height))
    return width, height, packed


class VideoFrameWriter:
    """Keep one bounded decoded frame; unchanged pixels need no Shell redraw.

    Compare the complete immutable bytes, including alpha and dimensions. This
    leaves moving frames, playback timing and audio untouched. A heartbeat keeps
    the consumer's watchdog alive during long still sections or identical loops.
    """
    def __init__(self, stream=None, clock=time.monotonic):
        self.stream = stream
        self.clock = clock
        self.previous = None
        self.last_output = 0

    def send(self, width, height, pixels):
        frame = (width, height, pixels)
        if self.previous == frame:
            if self.clock() - self.last_output >= 5:
                out = self.stream or sys.stdout.buffer
                out.write(HEADER.pack(b'DWH1', 0, 0, 0))
                out.flush()
                self.last_output = self.clock()
            return
        write_frame(width, height, pixels, self.stream)
        self.previous = frame
        self.last_output = self.clock()


def gif_frame_count(path):
    """Count validated GIF image blocks without decoding or retaining frame pixels."""
    # Map the source instead of copying the entire file into Python memory.
    # The animation decoder is isolated in this worker, not GNOME Shell.
    with path.open('rb') as file:
        if os.fstat(file.fileno()).st_size < 13:
            raise ValueError("Invalid GIF header")
        with mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as data:
            return _gif_frame_count_data(data)


def _gif_frame_count_data(data):
    if data[:6] not in (b"GIF87a", b"GIF89a"):
        raise ValueError("Invalid GIF header")
    canvas_width, canvas_height = struct.unpack_from('<HH', data, 6)
    if canvas_width == 0 or canvas_height == 0:
        raise ValueError("Invalid GIF dimensions")
    offset = 13
    if data[10] & 0x80:
        offset += 3 * (2 ** ((data[10] & 7) + 1))
    frames = 0

    def skip_blocks(position):
        while position < len(data):
            size = data[position]
            position += 1
            if size == 0:
                return position
            position += size
        raise ValueError("Truncated GIF data")

    while offset < len(data):
        marker = data[offset]
        offset += 1
        if marker == 0x3B:
            if not frames:
                raise ValueError("GIF contains no frames")
            return frames
        if marker == 0x21:
            if offset >= len(data):
                break
            offset += 1  # Extension label; delays come from the active decoder.
            offset = skip_blocks(offset)
        elif marker == 0x2C:
            if offset + 9 > len(data):
                break
            left, top, frame_width, frame_height = struct.unpack_from('<HHHH', data, offset)
            if (frame_width == 0 or frame_height == 0 or
                    left + frame_width > canvas_width or top + frame_height > canvas_height):
                raise ValueError("GIF frame dimensions exceed the canvas")
            packed = data[offset + 8]
            offset += 9
            if packed & 0x80:
                offset += 3 * (2 ** ((packed & 7) + 1))
            offset += 1  # LZW minimum code size
            offset = skip_blocks(offset)
            frames += 1
        else:
            raise ValueError("Invalid GIF block")
    raise ValueError("Truncated GIF data")


def timeval(seconds):
    result = GLib.TimeVal()
    result.tv_sec = int(seconds)
    result.tv_usec = int((seconds - int(seconds)) * 1_000_000)
    return result


def render_image(path, args):
    loader=GdkPixbuf.PixbufLoader.new()
    invalid=[]
    def prepare(source,w,h):
        fmt=source.get_format()
        if min(w,h)<=0 or w*h>300_000_000:
            invalid.append("Invalid or oversized source")
            source.set_size(1,1)
            return
        # Cover uses the larger ratio. Keep the texture sharp when switching
        # to Fit or Stretch, and never rasterize small photos above source size.
        if args.target_height: ratio=max(args.max_width/w,args.target_height/h)
        else: ratio=min(args.max_width/w,2160/h)
        if not fmt or not fmt.is_scalable(): ratio=min(ratio,1.)
        ratio=min(ratio,8192/w,8192/h,(MAX_PIXELS/(w*h))**.5)
        source.set_size(max(1,round(w*ratio)),max(1,round(h*ratio)))
    sig=loader.connect("size-prepared",prepare)
    try:
        with path.open("rb") as image:
            for chunk in iter(lambda:image.read(65536),b""):
                loader.write(chunk)
                if invalid: break
    finally:
        try: loader.close()
        finally: loader.disconnect(sig)
    if invalid: raise ValueError(invalid[0])
    pixbuf=loader.get_pixbuf()
    if not pixbuf: raise ValueError("Could not decode image")
    pixbuf=pixbuf.apply_embedded_orientation()
    if not pixbuf: raise ValueError("Could not orient the wallpaper")
    if args.target_height: write_frame(*pixbuf_frame(pixbuf,8192,8192))
    else: write_frame(*pixbuf_frame(pixbuf,args.max_width))


class GifTimeline:
    """Advance only at frame boundaries, using the installed decoder's delays.

    Older GdkPixbuf reports remaining time, Glycin reports full frame duration
    and may return True from advance even without a frame change. At an exact
    boundary both delay APIs describe the newly selected frame. Integer ms
    timestamps also avoid rounding across short-frame boundaries.
    """
    def __init__(self, animation, frame_count, loop):
        self.animation = animation
        self.frame_count = frame_count
        self.loop = loop
        self.finished = False
        self._reset(0)

    def _reset(self, start_ms):
        self.iterator = self.animation.get_iter(timeval(0))
        self.index = 0
        self.cycle_start_ms = start_ms
        self.next_ms = start_ms + max(1, self.iterator.get_delay_time())

    def advance(self, elapsed_ms):
        changed = False
        while elapsed_ms >= self.next_ms:
            boundary = self.next_ms
            if self.index + 1 == self.frame_count:
                if not self.loop:
                    self.finished = True
                    return changed
                # Discard whole elapsed cycles after backpressure instead of
                # replaying them. User looping overrides the file loop count.
                duration = boundary - self.cycle_start_ms
                start = boundary + int((elapsed_ms - boundary) // duration) * duration
                self._reset(start)
            else:
                # GLib.TimeVal constructed from exact integers prevents float
                # truncation to 199999 us at a 200 ms frame boundary.
                stamp = GLib.TimeVal()
                stamp.tv_sec, millis = divmod(boundary - self.cycle_start_ms, 1000)
                stamp.tv_usec = millis * 1000
                self.iterator.advance(stamp)
                self.index += 1
                self.next_ms = boundary + max(1, self.iterator.get_delay_time())
            changed = True
        return changed


def render_gif(path, args):
    frame_count = gif_frame_count(path)
    animation = GdkPixbuf.PixbufAnimation.new_from_file(str(path))
    if animation.is_static_image():
        write_frame(*pixbuf_frame(animation.get_static_image(), args.max_width))
        return
    timeline = GifTimeline(animation, frame_count, args.loop)
    started = time.monotonic()
    write_frame(*pixbuf_frame(timeline.iterator.get_pixbuf(), args.max_width))
    last_output = time.monotonic()
    while True:
        elapsed_ms = (time.monotonic() - started) * 1000
        remaining = max(0, (timeline.next_ms - elapsed_ms) / 1000)
        heartbeat_in = max(0, 5 - (time.monotonic() - last_output))
        time.sleep(min(heartbeat_in, max(1 / args.fps, remaining)))
        changed = timeline.advance((time.monotonic() - started) * 1000)
        if timeline.finished:
            return
        if changed:
            write_frame(*pixbuf_frame(timeline.iterator.get_pixbuf(), args.max_width))
            last_output = time.monotonic()
        elif time.monotonic() - last_output >= 5:
            # No duplicate pixels, texture upload or redraw for a held frame.
            sys.stdout.buffer.write(HEADER.pack(b'DWH1', 0, 0, 0))
            sys.stdout.buffer.flush()
            last_output = time.monotonic()


def render_video(path, args):
    gi.require_version("Gst", "1.0")
    from gi.repository import Gst
    Gst.init(None)
    # Action signals work with Gst's typelib; GstApp/GstVideo typelibs are optional.
    width = min(3840, args.max_width)
    sink = Gst.parse_bin_from_description(
        # Nearest timestamp sampling preserves frames at rounded WebM timestamps.
        # Drop-only skips 133 ms at a 15 fps limit. Keep
        # scaling in the decoder's native format so conversion sees fewer pixels.
        f"videorate skip-to-first=true max-rate={args.fps} ! videoscale ! videoconvert ! "
        f"video/x-raw,format=RGBA,width=[1,{width}],height=[1,2160],"
        f"pixel-aspect-ratio=1/1,framerate=[0/1,{args.fps}/1] ! "
        "appsink name=frames sync=true max-buffers=1 drop=true "
        "emit-signals=false wait-on-eos=false", True)
    frames = sink.get_by_name("frames")
    player = Gst.ElementFactory.make("playbin", "wallpaper")
    if player is None:
        raise RuntimeError("GStreamer playbin is missing; install gstreamer1.0-plugins-base")
    player.set_property("uri", path.as_uri())
    player.set_property("video-sink", sink)
    # GstPlayFlags VIDEO=1, AUDIO=2, TEXT=4, SOFT_VOLUME=16.
    flags = int(player.get_property("flags")) & ~4
    if args.muted:
        flags &= ~2
        player.set_property("audio-sink", Gst.ElementFactory.make("fakesink", None))
    player.set_property("flags", flags)
    player.set_property("mute", args.muted)
    bus = player.get_bus()
    has_frame = False
    output = VideoFrameWriter()
    started = time.monotonic()
    try:
        if player.set_state(Gst.State.PLAYING) == Gst.StateChangeReturn.FAILURE:
            raise RuntimeError("GStreamer could not start the media pipeline")
        while True:
            sample = frames.emit("try-pull-sample", 250 * Gst.MSECOND)
            if sample is not None:
                caps = sample.get_caps().get_structure(0)
                frame_width = caps.get_value("width")
                frame_height = caps.get_value("height")
                buffer = sample.get_buffer()
                pixels = buffer.extract_dup(0, buffer.get_size())
                # RGBA uses 4-byte aligned rows; no GstVideo metadata is required.
                output.send(frame_width, frame_height, pixels)
                has_frame = True
            message = bus.pop_filtered(Gst.MessageType.ERROR | Gst.MessageType.EOS)
            if message is not None:
                if message.type == Gst.MessageType.ERROR:
                    error, debug = message.parse_error()
                    raise RuntimeError(f"GStreamer: {error.message}")
                if not has_frame:
                    raise RuntimeError("Media contains no decodable video frames")
                if not args.loop:
                    return
                if not player.seek_simple(Gst.Format.TIME,
                                          Gst.SeekFlags.FLUSH | Gst.SeekFlags.KEY_UNIT, 0):
                    raise RuntimeError("Media does not support looping")
            if not has_frame and time.monotonic() - started > 15:
                raise RuntimeError("No video frame received in 15 seconds; check installed codecs")
    finally:
        player.set_state(Gst.State.NULL)


def parse_args(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--frame-file", help=argparse.SUPPRESS)
    parser.add_argument("--uri", required=True)
    parser.add_argument("--mode", choices=("image", "live"), required=True)
    parser.add_argument("--fps", type=int, default=15, choices=range(1, 61))
    parser.add_argument("--max-width", type=int, default=960)
    parser.add_argument("--target-height", type=int, default=0)
    parser.add_argument("--loop", action=argparse.BooleanOptionalAction, default=True)
    parser.add_argument("--muted", action=argparse.BooleanOptionalAction, default=True)
    args = parser.parse_args(argv)
    if args.target_height and (args.mode!="image" or not 1<=args.target_height<=8192):
        parser.error("Invalid static output height")
    if not 320 <= args.max_width <= (8192 if args.target_height else 3840):
        parser.error("Output width out of range")
    return args


def main():
    args = parse_args()
    # Larger bounded pipe writes reduce Shell main-loop callbacks per video frame.
    # Kernels may deny pipe resizing; the normal pipe remains fully functional.
    try:
        fcntl.fcntl(sys.stdout.fileno(), fcntl.F_SETPIPE_SZ, 1024 * 1024)
    except OSError:
        pass
    # Lower decoder CPU priority; Shell and foreground applications keep priority.
    try:
        os.nice(5)
    except OSError:
        pass
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
    global FRAME_BUFFER
    if args.frame_file:
        fd = os.open(args.frame_file, os.O_RDWR | os.O_NOFOLLOW)
        try:
            if os.fstat(fd).st_size != MAX_PIXELS * 4:
                raise ValueError('Invalid shared frame buffer size')
            FRAME_BUFFER = mmap.mmap(fd, MAX_PIXELS * 4, access=mmap.ACCESS_WRITE)
        finally:
            os.close(fd)
    path = local_path(args.uri)
    with path.open("rb") as file:
        magic = file.read(6)
    if args.mode == "image":
        render_image(path, args)
    elif magic in (b"GIF87a", b"GIF89a"):
        render_gif(path, args)
    else:
        render_video(path, args)


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        os._exit(0)
    except Exception as error:
        print(f"Iseul wallpaper: {error}", file=sys.stderr)
        sys.exit(1)
