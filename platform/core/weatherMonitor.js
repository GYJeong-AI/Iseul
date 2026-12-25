import Gio from 'gi://Gio';
import GLib from 'gi://GLib';
import {Lifetime} from './lifecycle.js';
import {readSmallFile,writeCache} from './asyncIo.js';
import {WeatherClient} from './weatherClient.js';
import {weatherLocation,weatherKey,weatherUrl,weatherData} from '../shared/weatherModel.js';

export class WeatherMonitor {
    constructor(onChange,{client=null,cacheFile=null,now=null}={}){
        this.life=new Lifetime();this.client=client??new WeatherClient();this.onChange=onChange;this.now=now??(()=>Date.now()/1000);
        this.cacheFile=cacheFile??Gio.File.new_for_path(GLib.build_filenamev([GLib.get_user_cache_dir(),'desktop-widgets-next','weather-v1.json']));
        this.active=false;this.revision=0;this.lastAttempt=null;this.snapshot={data:null,loading:false,stale:false,updatedAt:null};
        this.life.connect(Gio.NetworkMonitor.get_default(),'network-changed',(_m,available)=>{if(available&&this.active)this.refresh();});
    }
    configure(raw,unit,minutes){
        const location=weatherLocation(raw),key=location?weatherKey(location,unit):'';
        const changed=key!==this.key,intervalChanged=minutes!==this.minutes;this.location=location;this.unit=unit;this.minutes=minutes;
        if(!changed){if(intervalChanged&&this.active&&!this.busy&&location)this.refresh();return;}
        this.key=key;this._stop();this.lastAttempt=null;this.snapshot={data:null,loading:false,stale:false,updatedAt:null};
        this.onChange(this.snapshot);if(this.active)this.refresh(true);
    }
    setActive(active){if(this.active===active||this.life.destroyed)return;this.active=active;this._stop();if(active)this.refresh(true);}
    _stop(){this.revision++;this.cancel?.cancel();this.cancel=null;this.life.cancel(this.next);this.life.cancel(this.deadline);this.busy=false;}
    _expire(){
        const age=this.now()-this.snapshot.updatedAt;
        if(this.snapshot.data&&(!Number.isFinite(age)||age< -300||age>=86400))
            this.snapshot={data:null,loading:false,stale:false,updatedAt:null};
    }
    _delay(){
        const now=this.now(),interval=Math.max(15,this.minutes??30)*60;
        const age=this.snapshot.updatedAt===null?Infinity:now-this.snapshot.updatedAt;
        const fresh=this.snapshot.data&&!this.snapshot.error&&age>=-300&&age<interval;
        const sinceAttempt=this.lastAttempt===null?Infinity:now-this.lastAttempt;
        return Math.max(fresh?interval-Math.max(0,age):0,sinceAttempt>=0?60-sinceAttempt:0,0);
    }
    _schedule(){
        this.life.cancel(this.next);
        let delay=Math.max(1,this._delay());
        if(this.snapshot.data)delay=Math.min(delay,Math.max(1,86400-(this.now()-this.snapshot.updatedAt)));
        this.next=this.life.timeout(delay*1000,()=>this.refresh());
    }
    async refresh(loadCache=false){
        if(this.life.destroyed||!this.active||!this.location||this.busy)return;
        this.life.cancel(this.next);this.busy=true;
        const revision=this.revision,cancel=new Gio.Cancellable(),key=this.key;this.cancel=cancel;
        const valid=()=>!this.life.destroyed&&this.active&&revision===this.revision;
        const deadline=this.life.timeout(25000,()=>cancel.cancel());this.deadline=deadline;
        if(loadCache&&!this.snapshot.data){
            try{
                const cached=JSON.parse(await readSmallFile(this.cacheFile.get_path(),cancel));
                if(valid()&&cached.key===key&&Number.isFinite(cached.savedAt)&&this.now()-cached.savedAt>=-300&&this.now()-cached.savedAt<86400){
                    this.snapshot={data:weatherData(cached.payload,this.unit),loading:false,stale:this.now()-cached.savedAt>=Math.max(15,this.minutes??30)*60,updatedAt:cached.savedAt};
                }
            }catch(_){/* Missing, expired or invalid cache is not current weather. */}
        }
        try{
            if(!valid())return;
            this._expire();
            if(this._delay()>0){this.snapshot={...this.snapshot,loading:false};this.onChange(this.snapshot);return;}
            this.lastAttempt=this.now();
            this.snapshot={...this.snapshot,loading:true};this.onChange(this.snapshot);
            if(!valid())return;
            const payload=await this.client.json(weatherUrl(this.location,this.unit),cancel);
            if(!valid())return;
            const data=weatherData(payload,this.unit),savedAt=this.now();
            this.snapshot={data,loading:false,stale:false,updatedAt:savedAt};this.onChange(this.snapshot);
            if(!valid())return;
            try{await writeCache(this.cacheFile,JSON.stringify({key,savedAt,payload}),cancel);}catch(_){/* Cache failure never hides current weather. */}
        }catch(_){if(valid()){this._expire();this.snapshot={...this.snapshot,loading:false,stale:Boolean(this.snapshot.data),error:true};this.onChange(this.snapshot);}}
        finally{
            this.life.cancel(deadline);
            if(valid()){this.busy=false;this.cancel=null;this._schedule();}
        }
    }
    destroy(){this.active=false;this._stop();this.onChange=()=>{};this.life.destroy();this.client.destroy();}
}
