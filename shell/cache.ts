import type {Monitor, Rect} from './domain.js';

// Account in physical pixels. The compositor chooses texture alignment and
// colour depth, so this is a pixel budget, not a promise about driver bytes.
export const pixelBudget = 4 * 1024 * 1024;

type Output = Monitor & {pixelScale?:number};

export function textureCost(card:Rect, monitors:Output[]):number {
    if(![card.x,card.y,card.width,card.height].every(Number.isInteger) ||
        card.width<1 || card.height<1) return Infinity;
    let scale=0;
    for(const m of monitors){
        if(card.x >= m.x+m.width || card.y >= m.y+m.height ||
           card.x+card.width<=m.x || card.y+card.height<=m.y)continue;
        const factor=m.pixelScale;
        // Fractional redirection resamples foreground glyphs. Spanning two
        // different scales can have the same effect. Paint directly there.
        if(!factor || !Number.isInteger(factor) || factor<1 || (scale && scale!==factor))
            return Infinity;
        scale=factor;
    }
    return scale ? (card.width+4)*(card.height+4)*scale*scale : Infinity;
}
