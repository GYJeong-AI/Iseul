"""Read the memory cost of documented NVML calls in this diagnostic process."""
from pathlib import Path
from probe_memory import maps
import ctypes as C,time,json,sys

def report(mode):
    stdout=[]
    libc=C.CDLL(None)
    def step(label):
        memory=maps('self')
        stdout.append(dict(label=label,memory=memory,cpu=time.process_time()))
    dev=C.c_void_p()
    step('start')
    lib=C.CDLL("libnvidia-ml.so.1")
    step('library')
    if lib.nvmlInit_v2()!=0:raise RuntimeError('NVML not available')
    step('init')
    if mode=='pci':
        pcis=sorted(p.resolve().name for p in Path('/sys/class/drm').glob('card*/device')
                    if (p/'vendor').is_file() and (p/'vendor').read_text().strip()=='0x10de')
        if not pcis:raise RuntimeError('no NVIDIA DRM')
        assert lib.nvmlDeviceGetHandleByPciBusId_v2(pcis[0].encode('ascii'),C.byref(dev))==0
    else:
        num=C.c_uint32()
        assert lib.nvmlDeviceGetCount_v2(C.byref(num))==0 and num.value>0
        step('count')
        assert lib.nvmlDeviceGetHandleByIndex_v2(0,C.byref(dev))==0
    step('handle')
    rates=(C.c_uint32*2)()
    assert lib.nvmlDeviceGetUtilizationRates(dev,rates)==0
    step('rate')
    from counters import Memory
    reading=Memory(C.sizeof(Memory)|(2<<24))
    assert lib.nvmlDeviceGetMemoryInfo_v2(dev,C.byref(reading))==0
    step('vram')
    libc.malloc_trim(C.c_size_t(0))
    step('release allocator')
    for _ in range(8):
        assert lib.nvmlDeviceGetUtilizationRates(dev,rates)==0
        assert lib.nvmlDeviceGetMemoryInfo_v2(dev,C.byref(reading))==0
    step('repeat')
    assert lib.nvmlShutdown()==0
    step('shutdown')
    return stdout
if __name__=='__main__':
    trace=report(sys.argv[1])
    Path(sys.argv[2]).write_text(json.dumps(trace,indent=2))
    for item in trace:
        print(item['label'],round(item['cpu']*1e3,1),[(k,v['Pss'])for k,v in list(item['memory'].items())[:4]])
