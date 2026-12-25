export const MAX_FOLDERS = 12;

export function localFolderUri(value) {
    if (typeof value !== 'string' || value.length > 8192 || !/^file:\/\/(?:localhost)?\//.test(value))
        throw new Error('로컬 폴더만 추가할 수 있습니다.');
    let path;
    try { path = decodeURIComponent(value.replace(/^file:\/\/(?:localhost)?/, '')); }
    catch (_) { throw new Error('폴더 주소를 확인하세요.'); }
    if (/[\0-\x1f\x7f]/.test(path) || /[?#]/.test(value)) throw new Error('폴더 주소를 확인하세요.');
    const segments = [];
    for (const segment of path.split('/')) {
        if (!segment || segment === '.') continue;
        if (segment === '..') segments.pop(); else segments.push(segment);
    }
    return 'file:///' + segments.map(encodeURIComponent).join('/');
}

export function decodeFolders(raw) {
    if (typeof raw !== 'string' || raw.length > 100000) throw new Error('폴더 목록을 확인하세요.');
    let entries;
    try { entries = JSON.parse(raw); } catch (_) { throw new Error('폴더 목록을 확인하세요.'); }
    if (!Array.isArray(entries) || entries.length > MAX_FOLDERS) throw new Error('폴더는 최대 12개까지 추가할 수 있습니다.');
    const seen = new Set();
    return entries.map(entry => {
        const uri = localFolderUri(entry?.uri);
        if (seen.has(uri)) throw new Error('이미 추가한 폴더입니다.');
        seen.add(uri);
        const name = typeof entry.name === 'string' ? entry.name.replace(/[\0-\x1f\x7f]/g, '').trim().slice(0, 80) : '';
        return {uri, name: name || decodeURIComponent(uri.split('/').pop()) || '/'};
    });
}

export function encodeFolders(entries) { return JSON.stringify(decodeFolders(JSON.stringify(entries))); }

export const FOLDER_EXAMPLES = Object.freeze([
    {name: 'Documents', uri: 'file:///example/Documents'},
    {name: 'Projects', uri: 'file:///example/Projects'},
    {name: 'Downloads', uri: 'file:///example/Downloads'},
]);
