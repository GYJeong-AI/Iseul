//! Minimal optional NVML client using the V2 reserved-memory breakdown.
//! No link-time dependency on a particular NVIDIA driver. All raw pointers
//! are confined here in the telemetry process, never loaded into GNOME Shell.
use crate::gpu::Device;
use std::ffi::{c_char, c_int, c_uint, c_void};
use std::ptr;

type Gpu = *mut c_void;
type Status = c_int;
type Initialize = unsafe extern "C" fn() -> Status;
type Shutdown = unsafe extern "C" fn() -> Status;
type Count = unsafe extern "C" fn(*mut c_uint) -> Status;
type Handle = unsafe extern "C" fn(c_uint, *mut Gpu) -> Status;
type ReadMemory = unsafe extern "C" fn(Gpu, *mut Memory) -> Status;
type ReadRates = unsafe extern "C" fn(Gpu, *mut Rates) -> Status;

#[repr(C)]
#[derive(Default)]
struct Memory {
    version: u32,
    total: u64,
    reserved: u64,
    free: u64,
    used: u64,
}

impl Memory {
    fn allocated(&self) -> u64 {
        // V2 on new drivers reports allocations and reservations separately.
        // Older drivers included the reservation in used. Reconcile only
        // when the per-byte accounting identity confirms that convention.
        if self.reserved > 0
            && self.used.checked_add(self.free) == Some(self.total)
            && self.reserved <= self.used
        {
            self.used - self.reserved
        } else {
            self.used
        }
    }
}

#[repr(C)]
#[derive(Default)]
struct Rates {
    gpu: c_uint,
    memory: c_uint,
}

#[link(name = "dl")]
extern "C" {
    fn dlopen(file: *const c_char, mode: c_int) -> *mut c_void;
    fn dlsym(lib: *mut c_void, sym: *const c_char) -> *mut c_void;
    fn dlclose(lib: *mut c_void) -> c_int;
}

struct Library(*mut c_void);
impl Drop for Library {
    fn drop(&mut self) {
        // SAFETY: This handle was successfully opened exactly once. The
        // outer client calls nvmlShutdown before its fields are dropped.
        unsafe {
            dlclose(self.0);
        }
    }
}

pub struct Client {
    _library: Library,
    shutdown: Shutdown,
    count: Count,
    handle: Handle,
    memory: ReadMemory,
    rates: ReadRates,
}

impl Client {
    pub fn open() -> Option<Self> {
        // SAFETY: nul-terminated SONAME, RTLD_NOW | RTLD_LOCAL. Signatures
        // follow nvml.h. Look up each exact version before initializing.
        unsafe {
            let raw = dlopen(b"libnvidia-ml.so.1\0".as_ptr().cast(), 2);
            if raw.is_null() {
                return None;
            }
            let library = Library(raw);
            macro_rules! symbol {
                ($name:literal,$sig:ty) => {{
                    let addr = dlsym(library.0, concat!($name, "\0").as_ptr().cast());
                    if addr.is_null() {
                        return None;
                    }
                    std::mem::transmute::<*mut c_void, $sig>(addr)
                }};
            }
            let initialize = symbol!("nvmlInit_v2", Initialize);
            let shutdown = symbol!("nvmlShutdown", Shutdown);
            let count = symbol!("nvmlDeviceGetCount_v2", Count);
            let handle = symbol!("nvmlDeviceGetHandleByIndex_v2", Handle);
            let memory = symbol!("nvmlDeviceGetMemoryInfo_v2", ReadMemory);
            let rates = symbol!("nvmlDeviceGetUtilizationRates", ReadRates);
            if initialize() != 0 {
                return None;
            }
            Some(Self {
                _library: library,
                shutdown,
                count,
                handle,
                memory,
                rates,
            })
        }
    }
    pub fn sample(&self) -> Option<Device> {
        let mut out = Device::default();
        let mut count = 0;
        // SAFETY: While borrowed, the library cannot unload. Only a
        // successful, non-null device handle is used. No pointer escapes.
        unsafe {
            if (self.count)(&mut count) != 0 || count > 128 {
                return None;
            }
            for index in 0..count {
                let mut handle = ptr::null_mut();
                if (self.handle)(index, &mut handle) != 0 || handle.is_null() {
                    continue;
                }
                let mut rates = Rates::default();
                let mut memory = Memory {
                    version: (2 << 24) | (std::mem::size_of::<Memory>() as u32),
                    ..Default::default()
                };
                let busy = ((self.rates)(handle, &mut rates) == 0).then_some(u64::from(rates.gpu));
                let ok = (self.memory)(handle, &mut memory) == 0;
                out.merge(Device::new(
                    busy,
                    ok.then_some(memory.allocated()),
                    ok.then_some(memory.total),
                ));
            }
        }
        (out.memory.is_some() || out.busy.is_some()).then_some(out)
    }
}

impl Drop for Client {
    fn drop(&mut self) {
        // SAFETY: Only initialized clients are constructed.
        unsafe {
            (self.shutdown)();
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn vram_distinguishes_reserved_from_allocated() {
        let mut m = Memory {
            version: 0,
            total: 12288,
            free: 11405,
            used: 503,
            reserved: 380,
        };
        assert_eq!(m.allocated(), 503);
        m.used = 883;
        assert_eq!(m.allocated(), 503);
        m.reserved = 0;
        assert_eq!(m.allocated(), 883);
    }
}
