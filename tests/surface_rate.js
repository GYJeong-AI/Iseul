import {exercise as surfaces} from './surfaces.js';
import {observe} from './rate_observer.js';
export const exercise=ctx=>observe(ctx,surfaces,'surfaces');
