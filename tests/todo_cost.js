// Measure actual main-loop stalls in an independent GJS process. The Python
// harness creates a unique synthetic dataset and directory for each sample.
import GLib from 'gi://GLib';
import Gio from 'gi://Gio';
const [library,dir]=ARGV;
if (!dir || !dir.startsWith(GLib.get_tmp_dir()+'/dwn-tasks-')) throw Error('Temporary data only');
const {TodoStore}=await import(Gio.File.new_for_path(library+'/platform/core/todoStore.js').get_uri());
const stall=async func=>{
    const time=()=>GLib.get_monotonic_time()/1000;
    const start=time();
    const gaps=[];
    let last=start;
    const tick=()=>{const current=time();gaps.push(current-last);last=current;return GLib.SOURCE_CONTINUE;};
    const id=GLib.timeout_add(GLib.PRIORITY_DEFAULT,1,tick);
    try{await func();}finally{GLib.source_remove(id);}
    tick();
    gaps.sort((a,b)=>a-b);
    return {ms:last-start,peak:gaps.at(-1),p95:gaps[Math.floor(gaps.length*.95)],over8:gaps.filter(n=>n>8.333).length};
};
const store=new TodoStore(dir);
const log={};
try{
    log.load=await stall(()=>store.load());
    for(const [type,text] of [['add','Step one'],['edit','오늘의 계획'],['complete'],['restore'],['delete']]) {
        log[type]=await stall(()=>store.apply({id:'probe',type,text}));
    }
    const bytes=GLib.file_get_contents('/proc/self/status')[1];
    log.peakKiB=Number(/VmHWM:\s*(\d+)/.exec(new TextDecoder().decode(bytes))[1]);
    print(JSON.stringify(log));
}finally{store.destroy();}
