// Share enumeration without importing a toolkit into the other process.
const maps = new WeakMap();
export function fontFamilies(fontMap) {
    let families = maps.get(fontMap);
    if (!families) {
        families = new Set(fontMap.list_families().map(family => family.get_name()));
        families.add('Sans');
        maps.set(fontMap, families);
    }
    return families;
}
