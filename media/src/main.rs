//! Bounded local movie decoder. Shell and Studio consume the same DWF1 stream.
//! The producer never overwrites the shared pixel plane before a consumer ACK.
mod pixels;
use std::{
    env,
    ffi::{c_char, c_int, c_void, CString, OsString},
    fs::{File, OpenOptions},
    io::{self, Read, Write},
    os::unix::{
        ffi::{OsStrExt, OsStringExt},
        fs::OpenOptionsExt,
        io::AsRawFd,
        process::CommandExt,
    },
    path::{Path, PathBuf},
    process::{Command, ExitCode},
    ptr::NonNull,
    time::{Duration, Instant},
};

const MAX: usize = 3840 * 2160 * 4;
type Result<T> = io::Result<T>;
fn invalid(error: &str) -> io::Error {
    io::Error::new(io::ErrorKind::InvalidData, error)
}

struct Options {
    path: PathBuf,
    shared: Option<PathBuf>,
    fps: i32,
    width: i32,
    looping: bool,
    muted: bool,
    inspect: bool,
    opaque_hint: bool,
    regions: bool,
}

fn local(uri: &str) -> Result<PathBuf> {
    let encoded = uri
        .strip_prefix("file://")
        .and_then(|v| v.strip_prefix("localhost/").or_else(|| v.strip_prefix('/')))
        .ok_or_else(|| invalid("A local file is required"))?;
    if encoded.starts_with('/') || encoded.contains(['?', '#']) {
        return Err(invalid("Invalid file URI"));
    }
    let mut path = vec![b'/'];
    let mut iter = encoded.bytes();
    while let Some(mut v) = iter.next() {
        if v == b'%' {
            let mut nibble = || {
                iter.next()
                    .and_then(|b| (b as char).to_digit(16))
                    .ok_or_else(|| invalid("Invalid URI escape"))
            };
            v = (nibble()? * 16 + nibble()?) as u8;
        }
        if v < 32 || v == 127 {
            return Err(invalid("Invalid file path"));
        }
        path.push(v);
    }
    if path.starts_with(b"//") {
        return Err(invalid("Remote paths are not accepted"));
    }
    Ok(PathBuf::from(OsString::from_vec(path)))
}

fn parse(args: &[String]) -> Result<Options> {
    let mut it = args.iter();
    let mut opaque_hint = false;
    let mut regions = false;
    let (mut path, mut shared) = (None, None);
    let (mut fps, mut width, mut muted, mut looping, mut inspect) = (15, 960, true, true, false);
    while let Some(arg) = it.next() {
        let mut next = || it.next().ok_or_else(|| invalid("Missing argument"));
        match arg.as_str() {
            "--uri" => path = Some(local(next()?)?),
            "--frame-file" => shared = Some(PathBuf::from(next()?)),
            "--mode" if next()? == "live" => {}
            "--fps" => fps = next()?.parse().map_err(|_| invalid("Invalid fps"))?,
            "--max-width" => width = next()?.parse().map_err(|_| invalid("Invalid width"))?,
            "--loop" => looping = true,
            "--no-loop" => looping = false,
            "--muted" => muted = true,
            "--no-muted" => muted = false,
            "--inspect" => inspect = true,
            "--opaque-hint" => opaque_hint = true,
            "--regions" => regions = true,
            _ => return Err(invalid("Invalid video option")),
        }
    }
    if !(1..=60).contains(&fps) || !(320..=3840).contains(&width) {
        return Err(invalid("Unsupported video settings"));
    }
    let path = path.ok_or_else(|| invalid("Choose a local movie"))?;
    Ok(Options {
        path,
        shared,
        fps,
        width,
        muted,
        looping,
        inspect,
        opaque_hint,
        regions,
    })
}

#[repr(C)]
struct Plane {
    data: *const u8,
    len: usize,
    width: c_int,
    height: c_int,
    stride: c_int,
}

extern "C" {
    fn dw_open(
        path: *const c_char,
        fps: c_int,
        width: c_int,
        muted: c_int,
        inspect: c_int,
    ) -> *mut c_void;
    fn dw_next(player: *mut c_void, plane: *mut Plane) -> c_int;
    fn dw_rewind(player: *mut c_void) -> c_int;
    fn dw_close(player: *mut c_void);
    fn dw_map(fd: c_int, len: usize) -> *mut u8;
    fn dw_unmap(addr: *mut u8, len: usize);
}

struct Player(NonNull<c_void>);
impl Drop for Player {
    fn drop(&mut self) {
        unsafe { dw_close(self.0.as_ptr()) }
    }
}
struct Shared(NonNull<u8>);
impl Drop for Shared {
    fn drop(&mut self) {
        unsafe { dw_unmap(self.0.as_ptr(), MAX) }
    }
}
impl Shared {
    fn open(path: &Path) -> Result<Self> {
        // Linux O_NOFOLLOW | O_NONBLOCK. The C boundary rechecks the opened
        // descriptor's size, ownership, permissions and link count before mmap.
        let fd = OpenOptions::new()
            .read(true)
            .write(true)
            .custom_flags(0o400000 | 0o4000)
            .open(path)?;
        let addr = unsafe { dw_map(fd.as_raw_fd(), MAX) };
        NonNull::new(addr)
            .map(Self)
            .ok_or_else(|| invalid("Expected private shared pixel file"))
    }
}

fn dimensions(p: &Plane) -> Result<(usize, usize, usize)> {
    if !(1..=3840).contains(&p.width)
        || !(1..=2160).contains(&p.height)
        || p.stride < p.width * 4
        || p.data.is_null()
    {
        return Err(invalid("Invalid frame layout"));
    }
    let (row, height, stride) = (p.width as usize * 4, p.height as usize, p.stride as usize);
    let n = stride
        .checked_mul(height - 1)
        .and_then(|n| n.checked_add(row))
        .ok_or_else(|| invalid("Stride overflow"))?;
    if n > p.len || n > isize::MAX as usize || row * height > MAX {
        return Err(invalid("Truncated frame"));
    }
    Ok((row, height, n))
}

struct Frames {
    opaque_hint: bool,
    regions: bool,
    shared: Option<Shared>,
    packed: Vec<u8>,
    prior: Option<((i32, i32), bool)>,
    sent: Instant,
}

fn header(w: i32, h: i32) -> [u8; 16] {
    let mut out = [0; 16];
    out[..4].copy_from_slice(if w == 0 { b"DWH1" } else { b"DWF1" });
    out[4..8].copy_from_slice(&w.to_le_bytes());
    out[8..12].copy_from_slice(&h.to_le_bytes());
    out[12..].copy_from_slice(&(w * h * 4).to_le_bytes());
    out
}

// Only use a band after the receiver has acknowledged a complete opaque
// frame with the same dimensions. The mapping still holds every pixel,
// so an unsupported or rejected GPU update can fall back immediately.
fn changed_header(w: i32, h: i32, change: &pixels::Change, regions: bool) -> [u8; 16] {
    let mut out = header(w, h);
    if change.opaque {
        let rows = change.end - change.first;
        // At very large sizes a GLib.Bytes -> Uint8Array band increases
        // Shell's heap pressure. Direct full-frame upload avoids that copy.
        if regions && w * h <= 1920 * 1080 && 8 * rows <= h as usize {
            out[2] = b'R';
            out[6..8].copy_from_slice(&(change.first as u16).to_le_bytes());
            out[10..12].copy_from_slice(&(rows as u16).to_le_bytes());
        } else {
            out[2] = b'O';
        }
    }
    out
}

impl Frames {
    fn send(&mut self, p: &Plane, out: &mut impl Write, ack: &mut impl Read) -> Result<()> {
        let (row, height, n) = dimensions(p)?;
        // dw_next() owns the sample and its read-only GstVideoFrame mapping
        // until this function returns and the next decoder call begins.
        let data = unsafe { std::slice::from_raw_parts(p.data, n) };
        let size = row * height;
        let shared = self.shared.is_some();
        let buf = if let Some(m) = self.shared.as_mut() {
            // No other writer, and the shell releases its reader by ACK.
            unsafe { std::slice::from_raw_parts_mut(m.0.as_ptr(), size) }
        } else {
            self.packed.resize(size, 0);
            &mut self.packed[..]
        };
        let key = (p.width, p.height);
        let previous = self.prior.filter(|(last, _)| *last == key).map(|(_, v)| v);
        if let Some(change) = pixels::update(
            data,
            buf,
            p.stride as usize,
            row,
            previous,
            self.opaque_hint,
        ) {
            let opaque = change.opaque;
            let h = changed_header(
                p.width,
                p.height,
                &change,
                shared && self.regions && previous == Some(true),
            );
            out.write_all(&h)?;
            if !shared {
                out.write_all(buf)?;
            }
            out.flush()?;
            if shared {
                let mut credit = [0];
                if ack.read_exact(&mut credit).is_err() || credit != *b"1" {
                    return Err(io::Error::from(io::ErrorKind::BrokenPipe));
                }
            }
            self.prior = Some((key, opaque));
        } else if self.sent.elapsed() >= Duration::from_secs(5) {
            out.write_all(&header(0, 0))?;
            out.flush()?;
        } else {
            return Ok(());
        }
        self.sent = Instant::now();
        Ok(())
    }
}

fn run() -> Result<()> {
    let args = env::args().skip(1).collect::<Vec<_>>();
    let opts = parse(&args)?;
    if !opts.path.is_file() {
        return Err(invalid("Select a regular movie file"));
    }
    let mut start = [0; 6];
    File::open(&opts.path)?.read_exact(&mut start)?;
    if matches!(&start, b"GIF87a" | b"GIF89a") {
        // GdkPixbuf's disposal and per-frame delays are used for GIFs,
        // including animations without a conventional filename suffix.
        let exe = env::current_exe()?;
        let worker = exe.parent().unwrap().join("platform/wallpaper/worker.py");
        if !worker.is_file() {
            return Err(invalid("Missing GIF worker"));
        }
        return Err(Command::new("/usr/bin/python3")
            .arg("-B")
            .arg(worker)
            .args(
                args.iter()
                    .filter(|s| !matches!(s.as_str(), "--inspect" | "--opaque-hint" | "--regions")),
            )
            .exec());
    }
    let file =
        CString::new(opts.path.as_os_str().as_bytes()).map_err(|_| invalid("Invalid path"))?;
    let mut frames = Frames {
        opaque_hint: opts.opaque_hint,
        regions: opts.regions && opts.fps <= 30,
        shared: opts.shared.as_deref().map(Shared::open).transpose()?,
        packed: vec![],
        prior: None,
        sent: Instant::now(),
    };
    let ptr = unsafe {
        dw_open(
            file.as_ptr(),
            opts.fps,
            opts.width,
            opts.muted.into(),
            opts.inspect.into(),
        )
    };
    let player = Player(NonNull::new(ptr).ok_or_else(|| invalid("Cannot start GStreamer"))?);
    let (mut out, mut input) = (io::stdout().lock(), io::stdin().lock());
    let mut last = Instant::now();
    let mut got = false;
    loop {
        let mut p = Plane {
            data: std::ptr::null(),
            len: 0,
            width: 0,
            height: 0,
            stride: 0,
        };
        match unsafe { dw_next(player.0.as_ptr(), &mut p) } {
            0 if !got => return Err(invalid("Media has no video frames")),
            0 if !opts.looping => return Ok(()),
            0 => {
                if unsafe { dw_rewind(player.0.as_ptr()) } == 0 {
                    return Err(invalid("Cannot seek to start"));
                }
                got = false;
                last = Instant::now();
            }
            1 => {
                frames.send(&p, &mut out, &mut input)?;
                got = true;
                last = Instant::now();
            }
            2 if last.elapsed() <= Duration::from_secs(15) => {}
            2 => return Err(invalid("Timed out waiting for media")),
            _ => return Err(invalid("GStreamer could not decode the movie")),
        }
    }
}
fn main() -> ExitCode {
    match run() {
        Ok(()) => ExitCode::SUCCESS,
        Err(e) if e.kind() == io::ErrorKind::BrokenPipe => ExitCode::SUCCESS,
        Err(e) => {
            eprintln!("Desktop Widgets media: {e}");
            ExitCode::FAILURE
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn uri() {
        assert_eq!(
            local("file:///tmp/dw%20%EC%84%9C%EC%9A%B8%23.mp4").unwrap(),
            PathBuf::from("/tmp/dw 서울#.mp4")
        );
        for s in [
            "file://server/video",
            "file:local",
            "https://host/data",
            "file:///%00",
            "file:///tmp/%",
            "file:////s/f",
            "file:///tmp/%g0",
        ] {
            assert!(local(s).is_err(), "{s}");
        }
    }
    #[test]
    fn options() {
        for (opt, value) in [
            ("--fps", "61"),
            ("--fps", "0"),
            ("--max-width", "4096"),
            ("--max-width", "-1"),
        ] {
            assert!(parse(&["--uri", "file:///tmp/dw", opt, value].map(str::to_string)).is_err());
        }
    }
    #[test]
    fn layout() {
        let mut p = Plane {
            data: b"abc".as_ptr(),
            len: 19,
            width: 2,
            height: 2,
            stride: 12,
        };
        assert!(dimensions(&p).is_err());
        p.len = 20;
        assert_eq!(dimensions(&p).unwrap(), (8, 2, 20));
        p.width = 3930;
        assert!(dimensions(&p).is_err());
    }
    #[test]
    fn alpha_hint_is_checked_per_frame() {
        let mut f = Frames {
            shared: None,
            opaque_hint: true,
            regions: false,
            packed: vec![],
            prior: None,
            sent: Instant::now(),
        };
        let mut out = vec![];
        let mut pixels = [25, 47, 97, 255, 0, 1, 2, 255];
        for (a, sig) in [(255, b"DWO1"), (254, b"DWF1"), (0, b"DWF1"), (255, b"DWO1")] {
            pixels[7] = a;
            let p = Plane {
                data: pixels.as_ptr(),
                width: 2,
                height: 1,
                len: 8,
                stride: 8,
            };
            out.clear();
            f.send(&p, &mut out, &mut io::empty()).unwrap();
            assert_eq!(&out[..4], sig);
            assert_eq!(&out[16..], pixels);
        }
    }
    #[test]
    fn held_frame() {
        let mut f = Frames {
            opaque_hint: false,
            regions: false,
            shared: None,
            packed: vec![],
            prior: None,
            sent: Instant::now(),
        };
        let data = [0u8; 8];
        let p = Plane {
            data: data.as_ptr(),
            width: 2,
            height: 1,
            len: 8,
            stride: 8,
        };
        let mut out = vec![];
        f.send(&p, &mut out, &mut io::empty()).unwrap();
        f.send(&p, &mut out, &mut io::empty()).unwrap();
        assert_eq!(out.len(), 24);
        f.sent -= Duration::from_secs(6);
        f.send(&p, &mut out, &mut io::empty()).unwrap();
        assert_eq!(&out[24..], &header(0, 0));
    }
}
