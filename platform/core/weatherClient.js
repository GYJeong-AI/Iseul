import Soup from 'gi://Soup?version=3.0';
import GLib from 'gi://GLib';
import {readStream,closeStream} from './asyncIo.js';

export class WeatherClient {
    constructor(){this.session=new Soup.Session({timeout:20,user_agent:'DesktopWidgets/11 (Open-Meteo weather widget)'});}
    async json(url,cancellable){
        if(!/^https:\/\/(api|geocoding-api)\.open-meteo\.com\/v1\//.test(url))throw new Error('Unexpected weather service');
        const message=Soup.Message.new('GET',url);message.set_flags(Soup.MessageFlags.NO_REDIRECT);
        message.request_headers.append('Accept','application/json');
        const stream=await new Promise((resolve,reject)=>this.session.send_async(message,GLib.PRIORITY_LOW,cancellable,
            (session,result)=>{try{resolve(session.send_finish(result));}catch(e){reject(e);}}));
        if(message.status_code!==200){closeStream(stream);throw new Error(`Weather HTTP ${message.status_code}`);}
        return JSON.parse(await readStream(stream,cancellable,65536));
    }
    destroy(){this.session.abort();}
}
