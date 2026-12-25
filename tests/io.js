import {launchTransfer} from './transfer.js';
export async function exercise(ctx) {
    ctx.s.set_string('ui-language','en');
    await launchTransfer(ctx);
}
