// DWF1 = packed RGBA, DWO1 = identical bytes, all alpha 255. DWH1 = progress.
// DWR1 = same full opaque plane. Upper 16 bits of size fields describe
// the changed band, relative to the preceding acknowledged frame.
export const HEADER_SIZE = 16;
export const MAX_FRAME_BYTES = 8294400 * 4;

export function parseFrameHeader(bytes) {
    if (bytes.length !== HEADER_SIZE ||
        bytes[0] !== 68 || bytes[1] !== 87 || ![70, 72, 79, 82].includes(bytes[2]) || bytes[3] !== 49)
        throw new Error('Invalid wallpaper decoder frame header');
    const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
    const region = bytes[2] === 82;
    const width = region ? view.getUint16(4, true) : view.getUint32(4, true);
    const height = region ? view.getUint16(8, true) : view.getUint32(8, true);
    const length = view.getUint32(12, true);
    if (bytes[2] === 72) {
        if (width || height || length)
            throw new Error('Invalid wallpaper decoder heartbeat');
        return {heartbeat: true};
    }
    if (!width || width > 8192 || !height || height > 8192 ||
        length !== width * height * 4 || length > MAX_FRAME_BYTES)
        throw new Error('Wallpaper decoder frame exceeds safe dimensions');
    if (region) {
        const y = view.getUint16(6, true);
        const rows = view.getUint16(10, true);
        if (!rows || rows * 8 > height || y + rows > height || width > 3840 || height > 2160)
            throw new Error('Invalid wallpaper update bounds');
        return {width,height,length,opaque:true,y,rows};
    }
    return bytes[2]===79 ? {width,height,length,opaque:true} : {width,height,length};
}

export function scaledRectangle(mediaWidth, mediaHeight, width, height, scaling, alignment = {x: 0.5, y: 0.5}) {
    if (scaling === 'stretch')
        return {x: 0, y: 0, width, height};
    const factor = scaling === 'contain'
        ? Math.min(width / mediaWidth, height / mediaHeight)
        : Math.max(width / mediaWidth, height / mediaHeight);
    const w = mediaWidth * factor;
    const h = mediaHeight * factor;
    return {x: (width - w) * (scaling === 'contain' ? 0.5 : unit(alignment.x)),
        y: (height - h) * (scaling === 'contain' ? 0.5 : unit(alignment.y)), width: w, height: h};
}

export function unit(value) {
    return Number.isFinite(value) ? Math.max(0, Math.min(1, value)) : 0.5;
}

export function monitorKey(monitor) {
    return monitor.connector || `index:${monitor.index}`;
}

export function parseFraming(value) {
    try {
        const object = JSON.parse(value);
        if (!object || typeof object !== 'object' || Array.isArray(object)) return {};
        return Object.fromEntries(Object.entries(object).slice(0, 64)
            .filter(([key, point]) => key.length <= 128 && point && typeof point === 'object')
            .map(([key, point]) => [key, {x: unit(point.x), y: unit(point.y)}]));
    } catch { return {}; }
}

export function framingFor(value, monitor) {
    return parseFraming(value)[monitorKey(monitor)] ?? {x: 0.5, y: 0.5};
}

// The compositor lays out logical pixels. Request physical detail without
// exceeding the existing shared-memory ceiling, in any orientation.
export function outputGrid(monitors) {
    const extent = key => Math.min(8192, Math.max(320,
        ...monitors.map(m => Math.round(m[key] * (m.pixelScale || 1)))));
    return {width: extent('width'), height: extent('height')};
}
