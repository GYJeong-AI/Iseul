// Only the visible neighbourhood crosses the process boundary. Never retain
// a full private history or the user's unknown metadata in GNOME Shell.
export const pageSize=5;
const maxRows=25;
export type Task={id:string,text:string,createdAt:string,completedAt?:string};
export type Snapshot={
    version:1,revision:string,undoRevision?:string,search:string,all:number,
    active:Task[],activeOffset:number,activeTotal:number,
    completed:Task[],completedOffset:number,completedTotal:number,
};
export function taskSnapshot(source:string):Snapshot {
    if(source.length>512*1024) throw Error('Invalid');
    const page=JSON.parse(source);
    if(page?.error) throw Error(String(page.error));
    const count=(x:number)=>Number.isSafeInteger(x) && x>=0;
    if(page?.version!==1 || !count(page.all) || typeof page.revision!=='string' ||
        !page.revision || typeof page.search!=='string' || page.search.length>500 ||
        (page.undoRevision!==undefined && (typeof page.undoRevision!=='string' ||
            !page.undoRevision || page.undoRevision.length>200 || page.undoRevision==='missing')) ||
        page.activeTotal+page.completedTotal>page.all)
        throw Error('Invalid');
    for(const key of ['active','completed']){
        const tasks=page[key],offset=page[key+'Offset'],total=page[key+'Total'];
        if(!count(offset) || !count(total) || offset>total || offset%maxRows ||
            !Array.isArray(tasks) || tasks.length!==Math.min(maxRows,total-offset)) throw Error('Invalid');
        for(const item of tasks){
            if(!item || typeof item.id!=='string' || !item.id || typeof item.text!=='string' ||
                !item.text.trim() || item.text.length>500 || typeof item.createdAt!=='string' ||
                (key==='completed' && typeof item.completedAt!=='string')) throw Error('Invalid');
        }
    }
    return page;
}
export function visibleTasks(data:Snapshot,done:boolean,start:number):Task[]|null{
    const count=done?data.completedTotal:data.activeTotal;
    const offset=done?data.completedOffset:data.activeOffset;
    const source=done?data.completed:data.active;
    if(start<offset || start+Math.min(pageSize,Math.max(count-start,0))>offset+source.length)return null;
    return source.slice(start-offset,start-offset+pageSize);
}
