export async function taskAction(ctx,tile,name){
    const {io,pause,check,reference}=ctx;
    if(!reference){
        await io.click(tile.edit);
        await pause(215);
        check(tile.menu?.isOpen&&tile[name]?.mapped,'task menu '+name);
    }
    await io.click(tile[name]);
    if(!reference)await pause(210);
}
