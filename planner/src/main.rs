//! Single bounded request on stdin. Only path arguments, no task text, appear
//! in process listings. Each process exits after responding, even on errors.
mod files;
mod library;
mod model;

use crate::{
    files::FileStore,
    model::{Book, Request},
};
use std::{
    env,
    io::{self, Read},
    path::PathBuf,
};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
enum Error {
    Invalid,
    Input,
    Large,
    Full,
    Conflict,
    Locked,
    Unsafe,
    Storage,
}
impl From<io::Error> for Error {
    fn from(_: io::Error) -> Self {
        Self::Storage
    }
}
impl From<serde_json::Error> for Error {
    fn from(_: serde_json::Error) -> Self {
        Self::Invalid
    }
}
type Result<T> = std::result::Result<T, Error>;

fn run() -> Result<serde_json::Value> {
    let mut paths = env::args_os().skip(1).map(PathBuf::from);
    let dir = paths.next().ok_or(Error::Input)?;
    let runtime = paths.next().ok_or(Error::Input)?;
    // No path is opened or written in validation mode. Studio passes the
    // exact preflight bytes rather than reopening files between checks.
    if dir.as_os_str() == "--check" {
        if paths.next().is_some() {
            return Err(Error::Input);
        }
        let tasks = runtime.as_os_str() == "tasks.json";
        if !tasks && runtime.as_os_str() != "library.json" {
            return Err(Error::Input);
        }
        let limit = if tasks {
            files::LIMIT
        } else {
            files::LIBRARY_LIMIT
        };
        let mut data = Vec::new();
        io::stdin()
            .lock()
            .take((limit + 1) as u64)
            .read_to_end(&mut data)?;
        if data.len() > limit {
            return Err(Error::Large);
        }
        if tasks {
            Book::parse(&data)?;
        } else {
            library::validate(&data)?;
        }
        return Ok(serde_json::json!({"valid":true}));
    }
    let mode = paths.next();
    if paths.next().is_some() {
        return Err(Error::Input);
    }
    let mut buf = Vec::new();
    io::stdin().lock().take(16_385).read_to_end(&mut buf)?;
    if buf.len() > 16_384 {
        return Err(Error::Input);
    }
    if let Some(mode) = mode {
        if mode.as_os_str() != "--remember" {
            return Err(Error::Input);
        }
        return library::remember(&dir, &runtime, &buf);
    }
    let mut req: Request = serde_json::from_slice(&buf).map_err(|_| Error::Input)?;
    if req.search.len() > 2048 {
        return Err(Error::Input);
    }
    if req.action.is_some() && req.undo.is_some() {
        return Err(Error::Input);
    }
    let write = req.action.is_some() || req.undo.is_some();
    let store = FileStore::open(&dir, &runtime, write)?;
    if (write || req.revision.is_some()) && req.revision.as_ref() != Some(&store.tag) {
        return Err(Error::Conflict);
    }
    let mut book = Book::parse(&store.bytes)?;
    if let Some(previous) = req.undo.take() {
        if store.tag == "missing" {
            return Err(Error::Conflict);
        }
        let bytes = store.previous(&runtime, &previous)?;
        let prior = Book::parse(&bytes)?;
        let tag = store.commit_checked(&bytes, Some(&previous))?;
        return Ok(prior.view(&req, tag));
    }
    if let Some(action) = req.action.take() {
        book.change(action, &mut req)?;
        let data = serde_json::to_vec(&book)?;
        let tag = store.commit(&data)?;
        let mut result = book.view(&req, tag);
        // A first insertion into an absent file has no previous file.
        // Never offer an older, unrelated recovery copy for that case.
        if store.tag != "missing" {
            if let Ok(old) = store.previous_tag() {
                if old != "missing" {
                    result["undoRevision"] = old.into();
                }
            }
        }
        return Ok(result);
    }
    Ok(book.view(&req, store.tag))
}
fn main() {
    match run() {
        Ok(view) => println!("{view}"),
        Err(err) => println!("{{\"error\":\"{err:?}\"}}"),
    }
}
