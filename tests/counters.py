"""Out-of-process GPU/energy sampling for a disposable Shell and its children.

No elevated counters or tracing. Driver-wide rates are deliberately kept
separate from samples the kernel or NVML can attribute to a lab process.
"""
from pathlib import Path
import ctypes as C
import json,os,re,sys,time

U=C.c_uint32
U64=C.c_uint64
P=C.c_void_p

class Memory(C.Structure):
    _fields_=[('version',U),('total',U64),('reserved',U64),('free',U64),('used',U64)]
class Process(C.Structure):
    _fields_=[('pid',U),('used',U64),('instance',U),('compute',U)]
class Sample(C.Structure):
    _fields_=[('pid',U),('stamp',U64),('sm',U),('mem',U),('encoder',U),('decoder',U)]

class Driver:
    def __init__(self):
        self.api=C.CDLL('libnvidia-ml.so.1')
        if self.api.nvmlInit_v2():raise RuntimeError('NVML unavailable')
        dev=P()
        if self.api.nvmlDeviceGetHandleByIndex_v2(U(0),C.byref(dev)):
            raise RuntimeError('Device not present')
        self.device=dev
        self.cursor=0
        self.processes=(Process*256)()
        self.samples=(Sample*1024)()
        self.status={}
        self.meta={}
        name=C.create_string_buffer(128)
        if self.call('GetName',name,U(128)):self.meta['device']=name.value.decode()
        if self.api.nvmlSystemGetDriverVersion(name,U(128))==0:self.meta['driver']=name.value.decode()
    def call(self,key,*args):
        try:
            status=getattr(self.api,'nvmlDevice'+key)(self.device,*args)
        except AttributeError:
            status='missing'
        self.status[str(key)+'/'+str(status)]=self.status.get(str(key)+'/'+str(status),0)+1
        return status==0
    def sample(self,targets):
        device={}
        usage=(U*2)()
        if self.call('GetUtilizationRates',C.byref(usage)):
            device.update(gpuPct=usage[0],memoryControllerPct=usage[1])
        # Device-wide operating points. Never set application clocks or
        # power modes, and never assume a constant frequency from load %.
        for ident,key in ((0,'graphicsMHz'),(2,'memoryMHz')):
            clock=U()
            if self.call('GetClockInfo',U(ident),C.byref(clock)):
                device[key]=clock.value
        reading=Memory(C.sizeof(Memory)|(2<<24))
        if self.call('GetMemoryInfo_v2',C.byref(reading)):
            device.update(usedBytes=reading.used,reservedBytes=reading.reserved)
        power=U()
        if self.call('GetPowerUsage',C.byref(power)):device['mW']=power.value
        energy=U64()
        if self.call('GetTotalEnergyConsumption',C.byref(energy)):device['mJ']=energy.value
        local={}
        for group in ('Graphics','Compute'):
            count=U(len(self.processes))
            if not self.call('Get'+group+'RunningProcesses_v3',C.byref(count),self.processes):continue
            for i in range(min(count.value,len(self.processes))):
                v=self.processes[i]
                if v.pid not in targets or v.used==2**64-1:continue
                entry=local.setdefault(v.pid,dict(role=targets[v.pid]))
                # A process can appear on both lists. Count its VRAM once.
                entry['vramBytes']=max(v.used,entry.get('vramBytes',0))
        count=U(len(self.samples))
        if self.call('GetProcessUtilization',self.samples,C.byref(count),U64(self.cursor)):
            for i in range(min(count.value,len(self.samples))):
                v=self.samples[i]
                self.cursor=max(self.cursor,v.stamp)
                if v.pid not in targets:continue
                entry=local.setdefault(v.pid,dict(role=targets[v.pid]))
                entry.setdefault('busy',[]).append(dict(stamp=v.stamp,gpuPct=v.sm,
                    memoryControllerPct=v.mem,encoderPct=v.encoder,decoderPct=v.decoder))
        return device,local
    def close(self):
        self.api.nvmlShutdown()

def process_tree(root):
    result={root:'shell'}
    pending=[root]
    while pending and len(result)<72:
        pid=pending.pop()
        try:
            base=Path('/proc')/str(pid)
            names=(base/'task'/str(pid)/'children').read_text().split()
            for text in names:
                child=int(text)
                if child in result:continue
                result[child]=Path('/proc',text,'comm').read_text().strip()
                pending.append(child)
        except OSError:continue
    return result

def drm(pid):
    clients={}
    try:
        base=Path('/proc')/str(pid)
        for entry in (base/'fd').iterdir():
            try:
                if not os.readlink(entry).startswith('/dev/dri/'):continue
                fields={}
                for line in (base/'fdinfo'/entry.name).read_text().splitlines():
                    key,_,text=line.partition(':')
                    if key.startswith('drm-'):fields[key]=text.strip()
                if not fields:continue
                client=fields.get('drm-client-id') or 'unspecified'
                name=fields.get('drm-pdev',fields.get('drm-driver','?'))+'/'+client
                clients[name]=fields
            except OSError:continue
    except OSError:return {}
    return clients

def mappings(pid):
    try:
        names=set()
        for line in Path('/proc',str(pid),'maps').read_text().splitlines():
            name=line.rsplit('/',1)[-1]
            if re.match('(lib(GL|EGL|vulkan|gbm|gallium|nvidia|LLVM)|[a-z]+_dri).*so',name):names.add(name)
        return sorted(names)
    except OSError:return []

def record(shell,root):
    if root!=Path(os.environ['DWN_LAB'])/'result' or root.parent/'user'!=Path.home():
        raise ValueError('Private test directory required')
    proc=Path('/proc',str(shell))
    if int((proc/'stat').read_text().split(') ')[1].split()[1])!=os.getppid() or (proc/'comm').read_text().strip()!='gnome-shell':
        raise ValueError('Lab child only')
    info={'name':'GNOME virtual display','libglAlwaysSoftware':os.getenv('LIBGL_ALWAYS_SOFTWARE'),
          'shell':shell,'periodMs':300}
    try:
        driver=Driver()
        info['nvml']=driver.meta
    except (RuntimeError,OSError,AttributeError) as error:
        info['nvml']=str(error)
        driver=None
    info['cpuPowerInterfaces']={str(f):os.access(f,os.R_OK) for f in Path('/sys/class/powercap').glob('*/energy_uj')}
    next_time=time.monotonic()
    count=0
    with (root/'sensors.jsonl').open('w',encoding='utf-8') as file:
        try:
            while proc.exists() and not (root/'run.json').is_file():
                start=time.monotonic()
                targets=process_tree(shell)
                row={'ms':start*1000,'realtimeUs':time.time_ns()//1000}
                if driver:row['board'],row['attributed']=driver.sample(targets)
                if count%3==0:
                    row['drm']={pid:dict(role=role,clients=values) for pid,role in targets.items()
                                if (values:=drm(pid))}
                if count%15==0:
                    row['rendererFiles']={pid:dict(role=role,libraries=names) for pid,role in targets.items()
                                if (names:=mappings(pid))}
                row['acquisitionMs']=(time.monotonic()-start)*1e3
                print(json.dumps(row,separators=(',',':')),file=file,flush=True)
                count+=1
                next_time+=.30
                time.sleep(max(0,next_time-time.monotonic()))
        finally:
            if driver:
                info['status']=driver.status
                driver.close()
            info['observerCpuSec']=time.process_time()
            info['count']=count
            (root/'counters.json').write_text(json.dumps(info,indent=2))

if __name__=='__main__':
    record(int(sys.argv[1]),Path(sys.argv[2]))
