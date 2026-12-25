// Integer stage rectangles. Splitting preserves exposed edges and removes
// overlaps exactly; it never captures a pixel inside a covering application.
export function subtractRectangles(rect, covers) {
    let regions = rect.width > 0 && rect.height > 0 ? [{...rect}] : [];
    for (const cover of covers) {
        regions = regions.flatMap(r => {
            const left = Math.max(r.x, cover.x);
            const top = Math.max(r.y, cover.y);
            const right = Math.min(r.x + r.width, cover.x + cover.width);
            const bottom = Math.min(r.y + r.height, cover.y + cover.height);
            if (left >= right || top >= bottom)
                return [r];
            return [
                {x: r.x, y: r.y, width: r.width, height: top - r.y},
                {x: r.x, y: bottom, width: r.width, height: r.y + r.height - bottom},
                {x: r.x, y: top, width: left - r.x, height: bottom - top},
                {x: right, y: top, width: r.x + r.width - right, height: bottom - top},
            ].filter(p => p.width > 0 && p.height > 0);
        });
    }
    return regions;
}
