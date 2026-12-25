import Clutter from 'gi://Clutter';
import Gio from 'gi://Gio';
import * as Main from 'resource:///org/gnome/shell/ui/main.js';
import {devices,normal} from './devices.js';

export async function exercise(ctx) {
    const {ext,s,actor,entries,assets,ids,pause,check,save,rect,shot}=ctx;
    const io=devices(ctx);
    await io.move(417,389,200);
    await io.move(580,517,420);
    await normal(ctx);
    for(const id of ids) if(!['storage','folders'].includes(id)) s.set_boolean(id+'-visible',false);
    const report=[];
    const {storagePart}=await import(Gio.File.new_for_path(ext.path).get_uri()+'/platform/shared/storageModel.js');
    const media=Array.from({length:13},(_,index)=>{
        const path=['/','/home','/work'][index]??('/run/media/lab/External disk '+index);
        return storagePart({path,key:String(index)},512e9,96.5e9-index*1e9,390e9+index*1e9);
    });
    const favorites=Array.from({length:12},(_,i)=>({name:'폴더 '+(i+1)+'   ·   '+'포트폴리오 '.repeat(i),uri:assets+'user/'+i}));
    s.set_string('ui-language','ko');
    s.set_string('folders-locations',JSON.stringify(favorites));
    s.set_boolean('storage-show-detail',true);
    await pause(330);
    const tile=id=>entries().get(id).tile;
    const storage=tile('storage');
    storage.monitor.setActive(false);
    storage.monitor.refresh=()=>{};
    const sample=(length,failed=0)=>storage.render({parts:media.slice(0,length),failed,loading:false});
    async function inspect(name) {
        await pause(370);
        const data={name};
        for(const id of ['storage','folders']){
            const [x,y,w,h]=rect(actor(id));
            const labels=tile(id).list.get_children().filter(a=>a.visible).map(a=>a.accessible_name);
            data[id]={x,y,w,h,bottom:y+h,available:Main.layoutManager.primaryMonitor.height,labels};
        }
        report.push(data);
        save('lists',report);
        await shot(name);
    }
    sample(1);
    await inspect('typical');
    sample(13);
    await inspect('many');
    s.set_int('folders-body-size',26);
    s.set_int('storage-body-size',22);
    await inspect('large');
    if(!storage.pager) return;
    for(const shot of report) for(const id of ['storage','folders'])
        check(shot[id].bottom<shot[id].available,id+' title and rows fit '+shot.name);
    check(storage.rows.get('0').titleLabel.text==='시스템'&&
        storage.rows.get('0').valueLabel.text.includes('사용'),'translated used and volume');
    check(storage.reserve.visible&&storage.reserve.text.includes('25.5 GB'),'reserved blocks distinct');
    const go=async(id,forward,pointer=false)=>{
        const pager=tile(id).pager;
        const before=pager.index;
        const target=forward?pager.next:pager.prev;
        if(pointer) await io.click(target);
        else {
            global.stage.set_key_focus(target);
            await io.key(Clutter.KEY_space);
        }
        await pause(150);
        check(pager.index===before+(forward?1:-1),id+' '+(pointer?'pointer':'keyboard')+' page '+pager.index);
    };
    await go('storage',true,true);
    await go('storage',true);
    check(storage.pathLabel.text.includes('External disk')&&storage.detail.text.includes('512 GB'),'new volume details match visible page');
    await go('storage',false);
    await go('folders',true,true);
    await go('folders',true);
    await inspect('last');
    check(tile('folders').list.get_children().filter(a=>a.visible).at(-1).accessible_name.includes('12'),'last folder');
    await go('folders',false);
    await go('folders',false,true);
    sample(2,1);
    await inspect('partial');
    check(!storage.pager.actor.visible&&storage.pathLabel.text.includes('/')&&storage.problem.visible,'unmount and incomplete sample');
    sample(0,1);
    check(!storage.reserve.visible&&!storage.bar.visible&&!storage.detail.visible&&!storage.problem.visible,'no stale totals');
    sample(1);
    s.set_boolean('storage-show-detail',false);
    check(!storage.reserve.visible&&!storage.detail.visible&&!storage.breakdown.visible,'detail disabled');
    s.set_string('folders-locations','[]');
    await pause(180);
    check(!tile('folders').pager.actor.visible&&tile('folders').list.get_first_child().accessible_name==='폴더 추가','translated empty state');
    global.stage.set_key_focus(null);
    io.close();
}
