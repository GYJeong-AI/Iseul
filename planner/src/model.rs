//! The v1 JSON file is the source of truth. Keep untouched rows as slices,
//! including unknown fields and numbers outside JavaScript's integer range.
use crate::{Error, Result};
use chrono::{DateTime, NaiveDate, NaiveDateTime};
use serde::{
    de::{self, MapAccess, Visitor},
    ser::{SerializeMap, SerializeSeq},
    Deserialize, Deserializer, Serialize, Serializer,
};
use serde_json::value::{to_raw_value, RawValue};
use std::{
    borrow::Cow,
    collections::{BTreeMap, HashSet},
    fmt,
};

const ACTIVE_LIMIT: usize = 1000;
const WINDOW: usize = 25;
const PAGE: usize = 5;
const MAX_ID: usize = 1024;

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Request {
    pub revision: Option<String>,
    /// The revision of the single existing local recovery copy. Never a path.
    pub undo: Option<String>,
    pub action: Option<Action>,
    #[serde(default)]
    pub search: String,
    #[serde(default)]
    pub active_page: usize,
    #[serde(default)]
    pub completed_page: usize,
}

#[derive(Deserialize)]
#[serde(deny_unknown_fields)]
pub struct Action {
    #[serde(rename = "type")]
    kind: Kind,
    id: String,
    text: Option<String>,
    now: String,
}
#[derive(PartialEq, Deserialize)]
#[serde(rename_all = "lowercase")]
enum Kind {
    Add,
    Edit,
    Complete,
    Delete,
    Restore,
}

#[derive(Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
struct Task<'a> {
    #[serde(borrow)]
    id: Cow<'a, str>,
    #[serde(borrow)]
    text: Cow<'a, str>,
    #[serde(borrow)]
    created_at: Cow<'a, str>,
    #[serde(skip_serializing_if = "Option::is_none")]
    completed_at: Option<Cow<'a, str>>,
}

fn valid_text(text: &str) -> bool {
    !text.contains('\0') && !text.trim().is_empty() && text.encode_utf16().take(501).count() <= 500
}
fn valid_date(iso: &str) -> bool {
    iso.len() <= 128
        && (DateTime::parse_from_rfc3339(iso).is_ok()
            || NaiveDate::parse_from_str(iso, "%Y-%m-%d").is_ok()
            || NaiveDateTime::parse_from_str(iso, "%Y-%m-%dT%H:%M:%S%.f").is_ok()
            || NaiveDateTime::parse_from_str(iso, "%Y-%m-%d %H:%M:%S%.f").is_ok())
}

type Fields<'a> = BTreeMap<String, &'a RawValue>;
pub(crate) struct Object<'a>(pub(crate) Fields<'a>);
impl<'de> Deserialize<'de> for Object<'de> {
    fn deserialize<D: Deserializer<'de>>(d: D) -> std::result::Result<Self, D::Error> {
        struct Unique;
        impl<'de> Visitor<'de> for Unique {
            type Value = Object<'de>;
            fn expecting(&self, f: &mut fmt::Formatter) -> fmt::Result {
                write!(f, "unique keys")
            }
            fn visit_map<M: MapAccess<'de>>(
                self,
                mut m: M,
            ) -> std::result::Result<Self::Value, M::Error> {
                let mut out = Fields::new();
                while let Some((k, v)) = m.next_entry()? {
                    if out.insert(k, v).is_some() {
                        return Err(de::Error::custom("duplicate field"));
                    }
                }
                Ok(Object(out))
            }
        }
        d.deserialize_map(Unique)
    }
}
struct Row<'a> {
    task: Task<'a>,
    raw: Cow<'a, RawValue>,
}
impl Row<'_> {
    // Replace just one field on an explicitly edited record.
    fn patch(&mut self, key: &str, value: Option<&str>) -> Result<()> {
        let Object(mut map) = serde_json::from_str(self.raw.get())?;
        let replacement;
        if let Some(text) = value {
            replacement = to_raw_value(text)?;
            map.insert(key.to_owned(), &replacement);
        } else {
            map.remove(key);
        }
        self.raw = Cow::Owned(to_raw_value(&map)?);
        Ok(())
    }
}
struct Rows<'a>(Vec<Row<'a>>);
impl<'a> Rows<'a> {
    fn read(raw: &'a RawValue, done: bool) -> Result<Self> {
        let source: Vec<&RawValue> = serde_json::from_str(raw.get())?;
        let mut rows = Vec::with_capacity(source.len().min(40000));
        for raw in source {
            let task: Task = serde_json::from_str(raw.get())?;
            if task.id.is_empty()
                || task.id.len() > MAX_ID
                || task.id.contains('\0')
                || !valid_text(&task.text)
                || !valid_date(&task.created_at)
                || (done && !task.completed_at.as_deref().is_some_and(valid_date))
            {
                return Err(Error::Invalid);
            }
            rows.push(Row {
                task,
                raw: Cow::Borrowed(raw),
            });
        }
        Ok(Self(rows))
    }
    fn window<'s>(
        &'s self,
        page: usize,
        done: bool,
        query: &str,
    ) -> (usize, usize, Vec<&'s Task<'a>>) {
        let matches = |r: &&Row| query.is_empty() || r.task.text.to_lowercase().contains(query);
        let count = if query.is_empty() {
            self.0.len()
        } else {
            self.0.iter().filter(matches).count()
        };
        let offset = page.saturating_mul(PAGE).min(count.saturating_sub(1)) / WINDOW * WINDOW;
        let mut items = Vec::with_capacity(WINDOW);
        let mut push = |r: &'s Row<'a>| items.push(&r.task);
        if done {
            self.0
                .iter()
                .rev()
                .filter(matches)
                .skip(offset)
                .take(WINDOW)
                .for_each(&mut push);
        } else {
            self.0
                .iter()
                .filter(matches)
                .skip(offset)
                .take(WINDOW)
                .for_each(&mut push);
        }
        (count, offset, items)
    }
}
impl Serialize for Rows<'_> {
    fn serialize<S: Serializer>(&self, s: S) -> std::result::Result<S::Ok, S::Error> {
        let mut list = s.serialize_seq(Some(self.0.len()))?;
        for row in &self.0 {
            list.serialize_element(&row.raw)?;
        }
        list.end()
    }
}
pub struct Book<'a> {
    top: Fields<'a>,
    active: Rows<'a>,
    completed: Rows<'a>,
}
impl Serialize for Book<'_> {
    fn serialize<S: Serializer>(&self, s: S) -> std::result::Result<S::Ok, S::Error> {
        let mut map = s.serialize_map(Some(self.top.len() + 2))?;
        for (key, value) in &self.top {
            map.serialize_entry(key, value)?;
        }
        map.serialize_entry("active", &self.active)?;
        map.serialize_entry("completed", &self.completed)?;
        map.end()
    }
}

impl<'a> Book<'a> {
    pub fn parse(data: &'a [u8]) -> Result<Self> {
        let Object(mut top) = serde_json::from_slice(data)?;
        if top.get("version").map(|v| v.get()) != Some("1") {
            return Err(Error::Invalid);
        }
        let active = Rows::read(top.remove("active").ok_or(Error::Invalid)?, false)?;
        let completed = Rows::read(top.remove("completed").ok_or(Error::Invalid)?, true)?;
        let mut ids = HashSet::with_capacity(active.0.len() + completed.0.len());
        for row in active.0.iter().chain(&completed.0) {
            if !ids.insert(row.task.id.as_ref()) {
                return Err(Error::Invalid);
            }
        }
        Ok(Self {
            top,
            active,
            completed,
        })
    }
    pub fn change(&mut self, action: Action, request: &mut Request) -> Result<()> {
        let Action {
            kind,
            id,
            text,
            now,
        } = action;
        if id.is_empty() || id.contains('\0') || id.len() > MAX_ID || !valid_date(&now) {
            return Err(Error::Input);
        }
        if matches!(kind, Kind::Add | Kind::Restore) && self.active.0.len() >= ACTIVE_LIMIT {
            return Err(Error::Full);
        }
        let text = text.as_deref().unwrap_or_default().trim();
        if matches!(kind, Kind::Add | Kind::Edit) && !valid_text(text) {
            return Err(Error::Input);
        }
        if kind == Kind::Add {
            if self
                .active
                .0
                .iter()
                .chain(&self.completed.0)
                .any(|r| r.task.id == id)
            {
                return Err(Error::Conflict);
            }
            let task = Task {
                id: id.into(),
                text: text.to_owned().into(),
                created_at: now.into(),
                completed_at: None,
            };
            let raw = Cow::Owned(to_raw_value(&task)?);
            request.active_page = self.active.0.len() / PAGE;
            request.search.clear();
            self.active.0.push(Row { task, raw });
            return Ok(());
        }
        let rows = if kind == Kind::Restore {
            &mut self.completed.0
        } else {
            &mut self.active.0
        };
        let idx = rows
            .iter()
            .position(|r| r.task.id == id)
            .ok_or(Error::Conflict)?;
        match kind {
            Kind::Edit => {
                let row = &mut rows[idx];
                row.patch("text", Some(text))?;
                row.task.text = Cow::Owned(text.to_owned());
            }
            Kind::Complete => {
                let mut row = rows.remove(idx);
                row.patch("completedAt", Some(&now))?;
                row.task.completed_at = Some(Cow::Owned(now));
                self.completed.0.push(row);
            }
            Kind::Restore => {
                let mut row = rows.remove(idx);
                row.patch("completedAt", None)?;
                row.task.completed_at = None;
                self.active.0.push(row);
            }
            Kind::Delete => {
                rows.remove(idx);
            }
            Kind::Add => unreachable!(),
        }
        Ok(())
    }
    pub fn view(&self, req: &Request, tag: String) -> serde_json::Value {
        let query = req.search.trim().to_lowercase();
        let (active_total, a, active) = self.active.window(req.active_page, false, &query);
        let (completed_total, b, completed) =
            self.completed.window(req.completed_page, true, &query);
        serde_json::json!({
            "version":1,"revision":tag,"active":active,"completed":completed,
            "activeTotal":active_total,"completedTotal":completed_total,
            "activeOffset":a,"completedOffset":b,"search":req.search,
            "all":self.active.0.len()+self.completed.0.len(),
        })
    }
}
