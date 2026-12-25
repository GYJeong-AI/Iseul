// No GI imports: shared by Shell, GTK and deterministic tests. Sizes are bytes.
export const STORAGE_COLORS = ['#9ed7ff', '#c9bbf3', '#99decc', '#f0d5ac', '#becde5', '#f3b8d0'];
const LOCAL_FS = new Set(['ext2','ext3','ext4','btrfs','xfs','f2fs','vfat','exfat','ntfs','ntfs3','fuseblk','zfs','hfs','hfsplus','apfs']);
const decode = value => value.replace(/\\(040|011|012|134)/g, (_, octal) => String.fromCharCode(parseInt(octal, 8)));
export function storageMounts(text) {
    const found = [];
    for (const line of text.split('\n')) {
        const [before, after] = line.split(' - ');
        if (!after) continue;
        const fields = before.split(' '), tail = after.split(' ');
        if (fields.length < 6 || tail.length < 2 || !LOCAL_FS.has(tail[0])) continue;
        const path = decode(fields[4]), source = decode(tail[1]);
        if (!path.startsWith('/') || (!source.startsWith('/dev/') && tail[0] !== 'zfs') ||
            /^\/dev\/(loop|ram|zram)/.test(source) ||
            /^\/(boot|dev|proc|sys|snap)(\/|$)/.test(path) ||
            (/^\/run(\/|$)/.test(path) && !path.startsWith('/run/media/')) ||
            /^\/var\/lib\/(docker|containers|snapd)(\/|$)/.test(path)) continue;
        const key = tail[0] === 'zfs' ? `zfs:${source.split('/')[0]}` : `${fields[2]}:${tail[0]}`;
        found.push({key,path,source,type:tail[0]});
    }
    // One capacity per underlying filesystem: prefer its root mount, then /home,
    // then the shortest user mount. Btrfs subvolumes/bind mounts share capacity.
    found.sort((a,b) => (a.path==='/'?-1:b.path==='/'?1:a.path==='/home'?-1:b.path==='/home'?1:
        a.path.length-b.path.length || a.path.localeCompare(b.path)));
    const seen = new Set();
    return found.filter(mount => {if(seen.has(mount.key))return false;seen.add(mount.key);return true;});
}
export function storagePart(mount, size, free, used = size - free) {
    if (![size,free,used].every(Number.isFinite) || size <= 0 || free < 0 || used < 0 || free > size || used > size) return null;
    const name = mount.path === '/' ? 'System' : mount.path === '/home' ? 'Home' : mount.path === '/work' ? 'Work' : mount.path.split('/').filter(Boolean).at(-1);
    const known = {'/':0,'/home':1,'/work':2};
    const index = known[mount.path] ?? [...mount.path].reduce((hash,c)=>(hash*31+c.charCodeAt(0))>>>0,0)%STORAGE_COLORS.length;
    return {...mount,name,size,free,used,reserved:Math.max(0,size-used-free),ratio:used/size,color:STORAGE_COLORS[index]};
}
export function storageTotals(parts) {
    const result = parts.reduce((sum,p)=>({size:sum.size+p.size,used:sum.used+p.used,free:sum.free+p.free}),{size:0,used:0,free:0});
    return {...result,ratio:result.size?result.used/result.size:0};
}
export function storageSize(bytes, {precise = false} = {}) {
    if (!Number.isFinite(bytes) || bytes < 0) return '—';
    const units=['B','KB','MB','GB','TB','PB'];let index=0;
    while(bytes>=1000 && index<units.length-1){bytes/=1000;index++;}
    // A live reading in GB or TB should still show changes on the order of a MB.
    const digits = precise ? Math.max(0, (index - 2) * 3) : (bytes >= 100 ? 0 : 1);
    return `${Number(bytes.toFixed(digits))} ${units[index]}`;
}
export function storageGeometry(parts,width,gap=3) {
    const total=storageTotals(parts).size;
    if(!total || !parts.length || width<=0)return [];
    gap=Math.min(gap,width/Math.max(1,parts.length*2));
    const available=Math.max(0,width-gap*(parts.length-1));let x=0;
    return parts.map(part=>{const w=available*part.size/total;const result={x,width:w,usedWidth:w*part.ratio,part};x+=w+gap;return result;});
}
export function drawStorageBar(cr,width,height,parts,liquid=false) {
    if(width<=0||height<=0)return;
    cr.save();const r=Math.min(height/2,width/2);
    cr.newPath();cr.arc(width-r,r,r,-Math.PI/2,0);cr.arc(width-r,height-r,r,0,Math.PI/2);
    cr.arc(r,height-r,r,Math.PI/2,Math.PI);cr.arc(r,r,r,Math.PI,Math.PI*1.5);cr.closePath();cr.clip();
    for(const segment of storageGeometry(parts,width)) {
        const color=segment.part.color;
        const rgb=liquid && color===STORAGE_COLORS[0]?[68/255,156/255,234/255]:
            liquid && color===STORAGE_COLORS[2]?[87/255,187/255,91/255]:
                [1,3,5].map(i=>parseInt(color.slice(i,i+2),16)/255);
        cr.setSourceRGBA(...rgb,.2);cr.rectangle(segment.x,0,segment.width,height);cr.fill();
        cr.setSourceRGBA(...rgb,1);cr.rectangle(segment.x,0,segment.usedWidth,height);cr.fill();
        if(segment.part.reserved>0) {
            const band=segment.width*segment.part.reserved/segment.part.size;
            cr.setSourceRGBA(...rgb,.55);
            cr.rectangle(segment.x+segment.usedWidth,0,band,height);
            cr.fill();
        }
    }
    cr.restore();
}
export const STORAGE_EXAMPLE = [
    storagePart({key:'system',path:'/'},200e9,72e9,128e9),
    storagePart({key:'home',path:'/home'},600e9,180e9,420e9),
    storagePart({key:'work',path:'/work'},200e9,36e9,164e9),
];
