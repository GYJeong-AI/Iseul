import {exercise as windows} from './terminal.js';
import {observe} from './rate_observer.js';
export const exercise=ctx=>observe(ctx,windows,'terminal_buttons');
