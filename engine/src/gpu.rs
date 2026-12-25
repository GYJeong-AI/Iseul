use std::{
    fs,
    path::Path,
    process::{Command, Stdio},
    thread,
    time::{Duration, Instant},
};

#[derive(Default, Debug)]
pub struct Device {
    pub busy: Option<u64>,
    pub memory: Option<(u64, u64)>,
}

impl Device {
    pub(crate) fn new(busy: Option<u64>, used: Option<u64>, total: Option<u64>) -> Self {
        Self {
            busy: busy.filter(|n| *n <= 100),
            memory: used.zip(total).filter(|(u, t)| *t > 0 && *u <= *t),
        }
    }
    fn csv(row: &str) -> Self {
        let mut columns = row.split(',').map(|f| f.trim().parse::<u64>().ok());
        let busy = columns.next().flatten();
        let mut bytes = || columns.next().flatten()?.checked_mul(1 << 20);
        Self::new(busy, bytes(), bytes())
    }
    pub(crate) fn merge(&mut self, device: Self) {
        // Peak utilisation, total memory across discrete cards. Do not invent
        // dedicated memory for a shared-memory GPU.
        self.busy = self.busy.max(device.busy);
        if let Some((used, total)) = device.memory {
            let (prev, capacity) = self.memory.unwrap_or_default();
            self.memory = prev.checked_add(used).zip(capacity.checked_add(total));
        }
    }
}

fn nvidia() -> Option<Device> {
    let executable = ["/usr/bin/nvidia-smi", "/usr/local/bin/nvidia-smi"]
        .into_iter()
        .find(|name| Path::new(name).is_file())?;
    let mut child = Command::new(executable)
        .args([
            "--query-gpu=utilization.gpu,memory.used,memory.total",
            "--format=csv,noheader,nounits",
        ])
        .stdin(Stdio::null())
        .stdout(Stdio::piped())
        .stderr(Stdio::null())
        .spawn()
        .ok()?;
    let deadline = Instant::now() + Duration::from_millis(1400);
    loop {
        match child.try_wait() {
            Ok(Some(status)) if status.success() => break,
            Ok(Some(_)) => return None,
            Ok(None) if Instant::now() < deadline => thread::sleep(Duration::from_millis(20)),
            _ => {
                let _ = child.kill();
                let _ = child.wait();
                return None;
            }
        }
    }
    let data = child.wait_with_output().ok()?.stdout;
    let mut result = Device::default();
    for row in std::str::from_utf8(&data).ok()?.lines() {
        result.merge(Device::csv(row));
    }
    Some(result)
}

#[derive(Default)]
pub struct Probe {
    library: Option<crate::nvml::Client>,
    retry: Option<Instant>,
}
impl Probe {
    fn nvidia(&mut self) -> Option<Device> {
        if self.retry.map_or(true, |due| Instant::now() >= due) {
            if self.library.is_none() {
                self.library = crate::nvml::Client::open();
            }
            if let Some(stats) = self.library.as_ref().and_then(|nv| nv.sample()) {
                return Some(stats);
            }
            self.library = None;
            self.retry = Some(Instant::now() + Duration::from_secs(60));
        }
        nvidia()
    }
    pub fn sample(&mut self) -> Device {
        let mut result = Device::default();
        let mut found_nvidia = false;
        if let Ok(entries) = fs::read_dir("/sys/class/drm") {
            for entry in entries.flatten() {
                let name = entry.file_name();
                if name
                    .to_str()
                    .and_then(|s| s.strip_prefix("card")?.parse::<u32>().ok())
                    .is_none()
                {
                    continue;
                }
                let device = entry.path().join("device");
                if fs::read_to_string(device.join("vendor"))
                    .unwrap_or_default()
                    .trim()
                    == "0x10de"
                {
                    found_nvidia = true;
                    continue;
                }
                let field = |k: &str| fs::read_to_string(device.join(k)).ok()?.trim().parse().ok();
                result.merge(Device::new(
                    field("gpu_busy_percent"),
                    field("mem_info_vram_used"),
                    field("mem_info_vram_total"),
                ));
            }
        }
        if found_nvidia
            || Path::new("/proc/driver/nvidia/gpus").is_dir()
            || Path::new("/dev/nvidiactl").exists()
        {
            if let Some(nv) = self.nvidia() {
                result.merge(nv);
            }
        }
        result
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn partial_gpu_and_mixed_adapters() {
        let mut stats = Device::csv("37,1024,4096");
        stats.merge(Device::csv("[N/A],513,2048"));
        stats.merge(Device::csv("83,[N/A],[N/A]"));
        assert_eq!(stats.busy, Some(83));
        assert_eq!(stats.memory, Some((1537 * 1048576, 6144 * 1048576)));
        assert_eq!(Device::csv("999,6144,2048").memory, None);
    }
}
