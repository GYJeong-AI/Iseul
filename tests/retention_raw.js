// Keep neither the samples nor the assertion text alive across collections.
import {exercise as retention} from './retention_shell.js';
import Gio from 'gi://Gio';
export async function exercise(ctx){
    if(Gio.File.new_for_path(ctx.dest).get_parent().get_path()!==ctx.dir)
        throw Error('Must use private test results');
    let count=0;
    const encoder=new TextEncoder();
    const emit=(key,obj)=>{
        const file=Gio.File.new_for_path(ctx.dest+key+'.jsonl');
        const stream=file.append_to(Gio.FileCreateFlags.PRIVATE,null);
        try{stream.write_all(encoder.encode(JSON.stringify(obj)+'\n'),null);}
        finally{stream.close(null);}
    };
    await retention({...ctx,emit,check:(ok,label)=>{
        if(!ok)throw Error(label);
        count++;
    }});
    ctx.check(count>=32,'lifecycle assertions '+count);
}
