use std::{fs, io::Read, time::Instant};

pub fn read(path: &str) -> String {
    let mut data = String::new();
    if let Ok(file) = fs::File::open(path) {
        if file.take(512 * 1024).read_to_string(&mut data).is_err() {
            data.clear();
        }
    }
    data
}

#[derive(Debug, Clone, Copy, PartialEq)]
pub struct Cpu {
    total: u64,
    idle: u64,
}
impl Cpu {
    pub fn parse(stat: &str) -> Option<Self> {
        let mut words = stat.lines().next()?.split_whitespace();
        if words.next()? != "cpu" {
            return None;
        }
        // guest and guest_nice have already been charged to user and nice.
        let mut counters = [0_u64; 8];
        for (i, item) in counters.iter_mut().enumerate() {
            match words.next() {
                Some(w) => *item = w.parse().ok()?,
                None if i < 4 => return None,
                None => break,
            }
        }
        let total = counters.iter().try_fold(0_u64, |a, b| a.checked_add(*b))?;
        Some(Self {
            total,
            idle: counters[3] + counters[4],
        })
    }
    pub fn usage(self, old: Self) -> Option<f64> {
        let elapsed = self.total.checked_sub(old.total)?;
        let idle = self.idle.checked_sub(old.idle)?;
        if elapsed == 0 || idle > elapsed {
            return None;
        }
        Some((elapsed - idle) as f64 * 100.0 / elapsed as f64)
    }
}

pub fn ram(mem: &str) -> Option<(u64, u64)> {
    let field = |name: &str| {
        mem.lines()
            .find_map(|line| line.strip_prefix(name))?
            .split_whitespace()
            .next()?
            .parse::<u64>()
            .ok()?
            .checked_mul(1024)
    };
    let total = field("MemTotal:")?;
    let available = field("MemAvailable:")?;
    if total == 0 {
        return None;
    }
    Some((total.checked_sub(available)?, total))
}

// The interface name is also the only string written into the NDJSON response.
pub fn interface_name(s: &str) -> bool {
    (1..=15).contains(&s.len())
        && s.bytes()
            .all(|b| b.is_ascii_alphanumeric() || b"._-:".contains(&b))
}

fn routes(v4: &str, v6: &str) -> Vec<(u32, String)> {
    let mut paths = vec![];
    for line in v4.lines() {
        let w: Vec<_> = line.split_whitespace().collect();
        if w.len() > 7
            && w[1] == "00000000"
            && w[7] == "00000000"
            && u32::from_str_radix(w[3], 16).unwrap_or(0) & 1 == 1
        {
            paths.push((w[6].parse().unwrap_or(u32::MAX), w[0].to_string()));
        }
    }
    for line in v6.lines() {
        let w: Vec<_> = line.split_whitespace().collect();
        if w.len() >= 10
            && w[0] == "00000000000000000000000000000000"
            && w[1] == "00"
            && u32::from_str_radix(w[8], 16).unwrap_or(0) & 1 == 1
        {
            paths.push((
                u32::from_str_radix(w[5], 16).unwrap_or(u32::MAX),
                w[9].to_string(),
            ));
        }
    }
    paths.sort_by_key(|p| p.0);
    paths
}

#[derive(Clone, Debug)]
pub struct Traffic {
    pub name: String,
    rx: u64,
    tx: u64,
    time: Instant,
}
impl Traffic {
    pub fn sample(dev: &str, v4: &str, v6: &str, interface: &str, now: Instant) -> Option<Self> {
        let mut cards = dev
            .lines()
            .filter_map(|line| {
                let (name, data) = line.rsplit_once(':')?;
                let name = name.trim();
                if !interface_name(name) {
                    return None;
                }
                let mut words = data.split_whitespace();
                let rx = words.next()?.parse().ok()?;
                let tx = words.nth(7)?.parse().ok()?;
                words.nth(6)?;
                Some(Self {
                    name: name.to_owned(),
                    rx,
                    tx,
                    time: now,
                })
            })
            .collect::<Vec<_>>();
        if interface != "auto" {
            return cards.into_iter().find(|c| c.name == interface);
        }
        cards.retain(|c| c.name != "lo");
        for (_, name) in routes(v4, v6) {
            if let Some(card) = cards.iter().find(|c| c.name == name) {
                return Some(card.clone());
            }
        }
        cards
            .into_iter()
            .filter(|c| {
                !["docker", "veth", "virbr", "br-", "tun", "tap", "wg"]
                    .iter()
                    .any(|prefix| c.name.starts_with(prefix))
            })
            .max_by_key(|c| c.rx)
    }

    pub fn rates(&self, old: &Self) -> Option<(u64, u64)> {
        let elapsed = self.time.checked_duration_since(old.time)?.as_secs_f64();
        if self.name != old.name || !(0.001..=30.0).contains(&elapsed) {
            return None;
        }
        let bytes_sec = |n: u64| (n as f64 / elapsed).round() as u64;
        Some((
            bytes_sec(self.rx.checked_sub(old.rx)?),
            bytes_sec(self.tx.checked_sub(old.tx)?),
        ))
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::time::Duration;
    #[test]
    fn proc_deltas() {
        let a = Cpu::parse("cpu 10 20 10 20 10 1 1 1 25").unwrap();
        let b = Cpu::parse("cpu 20 20 10 30 10 1 1 1 35").unwrap();
        assert_eq!(b.usage(a), Some(50.0));
        assert_eq!(a.usage(b), None);
        assert_eq!(a.usage(a), None);
        assert_eq!(Cpu::parse("cpu 10 bad"), None);
        assert_eq!(
            ram("MemTotal: 10 kB\nMemAvailable: 3 kB"),
            Some((7168, 10240))
        );
        assert_eq!(ram("MemTotal: 7 kB\nMemAvailable: 11 kB"), None);
    }
    #[test]
    fn network_resets_and_deltas() {
        let dev =
            "eth0: 100 0 0 0 0 0 0 0 900 0 0 0 0 0 0 0\nwlan0: 999 0 0 0 0 0 0 0 30 0 0 0 0 0 0 0";
        let now = Instant::now();
        let a =
            Traffic::sample(dev, "eth0 00000000 0 0003 0 0 10 00000000", "", "auto", now).unwrap();
        let b = Traffic::sample(
            &dev.replace("100", "500"),
            "",
            "",
            "eth0",
            now + Duration::from_secs(2),
        )
        .unwrap();
        assert_eq!(b.rates(&a), Some((200, 0)));
        assert_eq!(a.rates(&b), None);
        assert_eq!(
            Traffic::sample(dev, "", "", "auto", now).unwrap().name,
            "wlan0"
        );
        assert!(Traffic::sample(dev, "", "", "missing", now).is_none());
        assert!(!interface_name("../../proc"));
        assert!(!interface_name("bad\"name"));
    }
}
