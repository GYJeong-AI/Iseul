//! Subscribed by desktop adapters over private pipes. No timers when there
//! are no consumers. Each sample is a compact JSON line, not a shell command.
mod gpu;
mod metrics;
mod nvml;

use metrics::{read, Cpu, Traffic};
use std::{
    env,
    io::{self, BufRead, Write},
    thread,
    time::{Duration, Instant},
};

fn field(value: Option<u64>) -> String {
    value
        .map(|n| n.to_string())
        .unwrap_or_else(|| "null".into())
}

#[derive(Default)]
struct Sampler {
    cpu: Option<Cpu>,
    traffic: Option<Traffic>,
    gpu: gpu::Probe,
}

impl Sampler {
    fn snapshot(&mut self, flags: &str, interface: &str) -> String {
        let mut values = Vec::with_capacity(8);
        if flags.contains('c') {
            let current = Cpu::parse(&read("/proc/stat"));
            let percent = current.zip(self.cpu).and_then(|(n, old)| n.usage(old));
            self.cpu = current;
            values.push(format!(
                "\"cpu\":{}",
                field(percent.map(|n| n.round() as u64))
            ));
        }
        if flags.contains('r') {
            let stats = metrics::ram(&read("/proc/meminfo"));
            values.push(format!(
                "\"ram\":[{},{}]",
                field(stats.map(|s| s.0)),
                field(stats.map(|s| s.1))
            ));
        }
        if flags.contains('n') {
            let (v4, v6) = if interface == "auto" {
                (read("/proc/net/route"), read("/proc/net/ipv6_route"))
            } else {
                (String::new(), String::new())
            };
            let current =
                Traffic::sample(&read("/proc/net/dev"), &v4, &v6, interface, Instant::now());
            let rates = current
                .as_ref()
                .zip(self.traffic.as_ref())
                .and_then(|(n, old)| n.rates(old));
            let name = current.as_ref().map(|s| s.name.as_str()).unwrap_or("");
            values.push(format!(
                "\"net\":[\"{}\",{},{}]",
                name,
                field(rates.map(|r| r.0)),
                field(rates.map(|r| r.1))
            ));
            self.traffic = current;
        }
        if flags.contains('g') {
            let stats = self.gpu.sample();
            values.push(format!(
                "\"gpu\":{},\"vram\":[{},{}]",
                field(stats.busy),
                field(stats.memory.map(|m| m.0)),
                field(stats.memory.map(|m| m.1))
            ));
        }
        format!("{{{}}}", values.join(","))
    }
}

fn serve() -> io::Result<()> {
    let mut state = Sampler::default();
    let mut output = io::BufWriter::new(io::stdout().lock());
    // The controller schedules reads. Pipe backpressure bounds work to one
    // request per consumer. EOF terminates even after an unexpected Shell exit.
    for line in io::stdin().lock().lines() {
        let line = line?;
        let mut words = line.split_ascii_whitespace();
        let flags = words.next().unwrap_or("");
        let interface = words.next().unwrap_or("auto");
        if flags.is_empty()
            || flags.len() > 4
            || !flags.bytes().all(|c| b"crgn".contains(&c))
            || !metrics::interface_name(interface)
            || words.next().is_some()
        {
            writeln!(output, "{{\"error\":\"invalid request\"}}")?;
        } else {
            writeln!(output, "{}", state.snapshot(flags, interface))?;
        }
        output.flush()?;
    }
    Ok(())
}

fn main() -> io::Result<()> {
    let mut state = Sampler::default();
    match env::args().nth(1).as_deref() {
        Some("--serve") => serve(),
        Some("--panel") | Some("--genmon") => {
            let xml = env::args().nth(1).as_deref() == Some("--genmon");
            let a = Cpu::parse(&read("/proc/stat"));
            thread::sleep(Duration::from_millis(180));
            let usage = Cpu::parse(&read("/proc/stat"))
                .zip(a)
                .and_then(|(b, a)| b.usage(a));
            let memory =
                metrics::ram(&read("/proc/meminfo")).map(|(u, t)| u as f64 * 100.0 / t as f64);
            let pct = |x: Option<f64>| x.map(|n| format!("{n:.0}%")).unwrap_or_else(|| "—".into());
            let label = format!("CPU {}   RAM {}", pct(usage), pct(memory));
            if xml {
                println!("<txt>{label}</txt>");
            } else {
                println!("{label}");
            }
            Ok(())
        }
        Some("--once") => {
            state.snapshot("cn", "auto");
            thread::sleep(Duration::from_millis(240));
            println!("{}", state.snapshot("crgn", "auto"));
            Ok(())
        }
        _ => {
            eprintln!("dw-engine --serve | --once | --panel | --genmon");
            std::process::exit(2)
        }
    }
}
