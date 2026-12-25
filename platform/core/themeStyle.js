import {isLiquid} from '../shared/themeStyle.js';

export function syncLiquidClass(actor, settings) {
    const liquid = isLiquid(settings);
    if (liquid && !actor.has_style_class_name('dwn-liquid'))
        actor.add_style_class_name('dwn-liquid');
    else if (!liquid && actor.has_style_class_name('dwn-liquid'))
        actor.remove_style_class_name('dwn-liquid');
}
