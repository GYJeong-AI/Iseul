//! A transaction is local to the Next profile. The interprocess lock is
//! shared with the migration and restore tools, never with Desktop Widgets v41.
use crate::{Error, Result};
use std::{
    fs::{self, DirBuilder, File, Metadata, OpenOptions},
    io::{ErrorKind, Read, Write},
    os::unix::{
        fs::{DirBuilderExt, MetadataExt, OpenOptionsExt},
        io::AsRawFd,
    },
    path::{Path, PathBuf},
};

const EMPTY: &[u8] = br#"{"version":1,"active":[],"completed":[]}"#;
pub const LIMIT: usize = 8 * 1024 * 1024;

fn owned(info: &Metadata) -> bool {
    // SAFETY: geteuid takes no arguments and has no failure mode on Linux.
    info.uid() == unsafe { libc::geteuid() }
}
fn private(path: &Path) -> Result<()> {
    DirBuilder::new().recursive(true).mode(0o700).create(path)?;
    let meta = fs::symlink_metadata(path)?;
    if !meta.is_dir() || !owned(&meta) || meta.mode() & 0o022 != 0 {
        return Err(Error::Unsafe);
    }
    Ok(())
}
fn options() -> OpenOptions {
    let mut o = OpenOptions::new();
    o.custom_flags(libc::O_NOFOLLOW | libc::O_NONBLOCK)
        .mode(0o600);
    o
}
fn lock(runtime: &Path) -> Result<File> {
    let dir = runtime.join("dw-next");
    private(&dir)?;
    let file = options()
        .create(true)
        .truncate(false)
        .read(true)
        .write(true)
        .open(dir.join("profile.lock"))?;
    let meta = file.metadata()?;
    if !meta.is_file() || !owned(&meta) || meta.nlink() != 1 {
        return Err(Error::Unsafe);
    }
    // SAFETY: fd belongs to file and remains valid until drop. A nonblocking
    // lock also works on distributions with Rust older than File::try_lock.
    // The other file in this profile may be finishing fsync on the same
    // input turn. Back off only in this short-lived writer, never in Shell.
    for wait in [3, 9, 24, 0] {
        if unsafe { libc::flock(file.as_raw_fd(), libc::LOCK_EX | libc::LOCK_NB) } == 0 {
            return Ok(file);
        }
        if std::io::Error::last_os_error().kind() != ErrorKind::WouldBlock || wait == 0 {
            break;
        }
        std::thread::sleep(std::time::Duration::from_millis(wait));
    }
    Err(Error::Locked)
}
fn version(meta: &Metadata) -> Result<String> {
    if !meta.is_file() || !owned(meta) || meta.nlink() != 1 {
        return Err(Error::Unsafe);
    }
    if meta.size() > LIMIT as u64 {
        return Err(Error::Large);
    }
    Ok(format!(
        "{}:{}:{}:{}:{}:{}:{}",
        meta.dev(),
        meta.ino(),
        meta.len(),
        meta.mtime(),
        meta.mtime_nsec(),
        meta.ctime(),
        meta.ctime_nsec()
    ))
}
fn revision(path: &Path) -> Result<String> {
    match fs::symlink_metadata(path) {
        Ok(info) => version(&info),
        Err(e) if e.kind() == ErrorKind::NotFound => Ok("missing".into()),
        Err(e) => Err(e.into()),
    }
}

// create_new never follows a symlink. Do not remove anything we didn't create,
// even when recovering from a stale file left by a killed helper.
struct Pending {
    path: PathBuf,
    owned: bool,
}
impl Pending {
    fn publish(mut self, target: &Path) -> Result<()> {
        fs::rename(&self.path, target)?;
        self.owned = false;
        Ok(())
    }
}
impl Drop for Pending {
    fn drop(&mut self) {
        if self.owned {
            let _ = fs::remove_file(&self.path);
        }
    }
}
fn stage(dir: &Path, bytes: &[u8], role: &str) -> Result<Pending> {
    for attempt in 0..16 {
        let tmp = dir.join(format!(".dwn-{role}-{}-{attempt}", std::process::id()));
        let mut out = match options().create_new(true).write(true).open(&tmp) {
            Err(e) if e.kind() == ErrorKind::AlreadyExists => continue,
            result => result?,
        };
        let pending = Pending {
            path: tmp,
            owned: true,
        };
        out.write_all(bytes)?;
        out.sync_all()?;
        return Ok(pending);
    }
    Err(Error::Locked)
}

struct Record {
    name: &'static str,
    backup: &'static str,
    empty: &'static [u8],
    limit: usize,
}
const TASKS: Record = Record {
    name: "tasks.json",
    backup: ".dwn-tasks.previous",
    empty: EMPTY,
    limit: LIMIT,
};
pub const LIBRARY_LIMIT: usize = 128 * 1024;
const LIBRARY: Record = Record {
    name: "library.json",
    backup: ".dwn-library.previous",
    empty: br#"{"version":1,"items":[]}"#,
    limit: LIBRARY_LIMIT,
};

pub struct FileStore<'a> {
    record: Record,
    dir: &'a Path,
    path: PathBuf,
    guard: Option<File>,
    pub bytes: Vec<u8>,
    pub tag: String,
}
impl<'a> FileStore<'a> {
    pub fn open(dir: &'a Path, runtime: &Path, write: bool) -> Result<Self> {
        Self::load(dir, runtime, write, TASKS)
    }
    pub fn history(dir: &'a Path, runtime: &Path) -> Result<Self> {
        Self::load(dir, runtime, true, LIBRARY)
    }
    fn load(dir: &'a Path, runtime: &Path, write: bool, record: Record) -> Result<Self> {
        if !dir.is_absolute() || !runtime.is_absolute() {
            return Err(Error::Unsafe);
        }
        let guard = if write { Some(lock(runtime)?) } else { None };
        if write {
            private(dir)?;
        }
        if let Ok(info) = fs::symlink_metadata(dir) {
            if !info.is_dir() || !owned(&info) {
                return Err(Error::Unsafe);
            }
        }
        let path = dir.join(record.name);
        let tag = revision(&path)?;
        let bytes = if tag == "missing" {
            record.empty.to_vec()
        } else {
            let file = options().read(true).open(&path)?;
            let info = file.metadata()?;
            if version(&info)? != tag {
                return Err(Error::Conflict);
            }
            if info.len() > record.limit as u64 {
                return Err(Error::Large);
            }
            let mut data = Vec::with_capacity(info.len() as usize);
            (&file)
                .take(record.limit as u64 + 1)
                .read_to_end(&mut data)?;
            if data.len() > record.limit {
                return Err(Error::Large);
            }
            if version(&file.metadata()?)? != tag || revision(&path)? != tag {
                return Err(Error::Conflict);
            }
            data
        };
        Ok(Self {
            record,
            dir,
            path,
            guard,
            bytes,
            tag,
        })
    }
    pub fn previous_tag(&self) -> Result<String> {
        revision(&self.dir.join(self.record.backup))
    }
    pub fn previous(&self, runtime: &Path, expected: &str) -> Result<Vec<u8>> {
        if self.guard.is_none() || self.record.name != TASKS.name {
            return Err(Error::Locked);
        }
        if expected == "missing" || expected != self.previous_tag()? {
            return Err(Error::Conflict);
        }
        // Already under the writer lock. Read with the same ownership, size,
        // inode and symlink checks as the live document.
        let prior = Self::load(
            self.dir,
            runtime,
            false,
            Record {
                name: TASKS.backup,
                ..TASKS
            },
        )?;
        if prior.tag != expected {
            return Err(Error::Conflict);
        }
        Ok(prior.bytes)
    }
    pub fn commit(&self, bytes: &[u8]) -> Result<String> {
        self.commit_checked(bytes, None)
    }
    pub fn commit_checked(&self, bytes: &[u8], prior_tag: Option<&str>) -> Result<String> {
        if self.guard.is_none() {
            return Err(Error::Locked);
        }
        if bytes.len() > self.record.limit {
            return Err(Error::Large);
        }
        let pending = stage(self.dir, bytes, self.record.name)?;
        if revision(&self.path)? != self.tag {
            return Err(Error::Conflict);
        }
        if self.tag == "missing" {
            // Publish without replacing a newly created file.
            fs::hard_link(&pending.path, &self.path).map_err(|e| match e.kind() {
                ErrorKind::AlreadyExists => Error::Conflict,
                _ => e.into(),
            })?;
            drop(pending);
        } else {
            let backup = self.dir.join(self.record.backup);
            let previous_tag = revision(&backup)?;
            if let Some(expected) = prior_tag {
                if previous_tag != expected {
                    return Err(Error::Conflict);
                }
            }
            let previous = stage(self.dir, &self.bytes, "previous")?;
            if revision(&backup)? != previous_tag || revision(&self.path)? != self.tag {
                return Err(Error::Conflict);
            }
            previous.publish(&backup)?;
            if revision(&self.path)? != self.tag {
                return Err(Error::Conflict);
            }
            pending.publish(&self.path)?;
        }
        File::open(self.dir)?.sync_all()?;
        revision(&self.path)
    }
}
