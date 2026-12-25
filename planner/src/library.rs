//! Recent wallpapers use the same durable replace and profile lock as
//! tasks. Do not overwrite partially readable records or coerce extra fields.
use crate::{files::FileStore, model::Object, Error, Result};
use chrono::DateTime;
use serde::Deserialize;
use serde_json::{
    json,
    value::{to_raw_value, RawValue},
    Value,
};
use std::{
    collections::{BTreeMap, HashSet},
    path::Path,
};

const MAX_RECENT: usize = 128;
#[derive(Deserialize)]
#[serde(deny_unknown_fields, rename_all = "camelCase")]
struct Update {
    uri: String,
    kind: String,
    last_used: String,
}

fn local(uri: &str) -> bool {
    let Some(rest) = uri.strip_prefix("file:") else {
        return false;
    };
    let path = if let Some(s) = rest.strip_prefix("//") {
        if let Some(v) = s.strip_prefix("localhost/") {
            v
        } else if let Some(v) = s.strip_prefix('/') {
            v
        } else {
            return false;
        }
    } else if let Some(s) = rest.strip_prefix('/') {
        s
    } else {
        return false;
    };
    let mut bytes = path.bytes();
    while let Some(c) = bytes.next() {
        if c == b'?' || c == b'#' || c.is_ascii_control() {
            return false;
        }
        if c == b'%' {
            let mut digit = || bytes.next().and_then(|v| (v as char).to_digit(16));
            let (Some(a), Some(b)) = (digit(), digit()) else {
                return false;
            };
            if ((a * 16 + b) as u8).is_ascii_control() {
                return false;
            }
        }
    }
    true
}
fn parse<'a, T: Deserialize<'a>>(fields: &BTreeMap<String, &'a RawValue>, key: &str) -> Result<T> {
    Ok(serde_json::from_str(
        fields.get(key).ok_or(Error::Invalid)?.get(),
    )?)
}

pub fn validate(original: &[u8]) -> Result<()> {
    update(original, None).map(|_| ())
}
fn update(original: &[u8], request: Option<Update>) -> Result<Option<Vec<u8>>> {
    if let Some(req) = &request {
        if !local(&req.uri)
            || !matches!(req.kind.as_str(), "image" | "live")
            || DateTime::parse_from_rfc3339(&req.last_used).is_err()
        {
            return Err(Error::Input);
        }
    }
    let Object(mut header) = serde_json::from_slice(original)?;
    if parse::<u8>(&header, "version")? != 1 {
        return Err(Error::Invalid);
    }
    let mut items: Vec<&RawValue> = parse(&header, "items")?;
    if items.len() > MAX_RECENT {
        return Err(Error::Invalid);
    }
    let mut seen = HashSet::new();
    let mut found = None;
    let mut fields = BTreeMap::new();
    for (id, item) in items.iter().enumerate() {
        let Object(entry) = serde_json::from_str(item.get())?;
        let uri: String = parse(&entry, "uri")?;
        let kind: String = parse(&entry, "kind")?;
        let _: String = parse(&entry, "lastUsed")?;
        if !local(&uri) || !matches!(kind.as_str(), "image" | "live") || !seen.insert(uri.clone()) {
            return Err(Error::Invalid);
        }
        let Some(req) = &request else { continue };
        if uri == req.uri {
            fields = entry;
            found = Some((id, kind == req.kind));
        }
    }
    let Some(req) = request else { return Ok(None) };
    // Repeated first frames (unlock, resumed video, changed monitor) don't
    // count as a new selection. Validate the whole document before this exit.
    if let Some((id, same)) = found {
        if id == 0 && same {
            return Ok(None);
        }
        items.remove(id);
    }
    let uri = to_raw_value(&req.uri)?;
    let kind = to_raw_value(&req.kind)?;
    let time = to_raw_value(&req.last_used)?;
    fields.insert("uri".into(), &uri);
    fields.insert("kind".into(), &kind);
    fields.insert("lastUsed".into(), &time);
    let row = to_raw_value(&fields)?;
    items.insert(0, &row);
    items.truncate(MAX_RECENT);
    let rows = to_raw_value(&items)?;
    header.insert("items".into(), &rows);
    Ok(Some(serde_json::to_vec(&header)?))
}
pub fn remember(dir: &Path, runtime: &Path, input: &[u8]) -> Result<Value> {
    let req = serde_json::from_slice(input).map_err(|_| Error::Input)?;
    let store = FileStore::history(dir, runtime)?;
    if let Some(bytes) = update(&store.bytes, Some(req))? {
        store.commit(&bytes)?;
        Ok(json!({"changed":true}))
    } else {
        Ok(json!({"changed":false}))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn local_files() {
        for good in [
            "file:///x",
            "file:/other",
            "file://localhost/data/a%20b",
            "file:///바다.png",
            "file:///100%25.jpg",
        ] {
            assert!(local(good));
        }
        for bad in [
            "",
            "http://host",
            "file://host/x",
            "file:///x%00",
            "file:///a%",
            "file:foo",
            "file:///x?y",
            "file:///x#part",
        ] {
            assert!(!local(bad));
        }
    }
}
