"""Read reference samples and count original, exact sRGB pixels in isolated captures.

The reference is supplied locally for a run. Its pixels and path are never
embedded in any distribution. The report lists the regions, digests and results.
"""
from pathlib import Path
import statistics
import sys
from PIL import Image
from compare_release import export
from prism_audit import out, sha
from prism_visual import base, pair, pic, load, color_count, initial, evidence

REFERENCE = 'bcf821b464d4454d485b9d75b17159c73eeaf1fe1f7309b664b3dce3d667c613'
BLUE = (68, 156, 234)
GREEN = (87, 187, 91)
INSIDE = (63, 143, 227)


def hexcode(rgb):
    return '#%02X%02X%02X' % tuple(rgb)


def sample(path):
    assert sha(path) == REFERENCE
    image = Image.open(path).convert('RGB')
    assert image.size == (328, 312)
    results = []
    for role, expected, bounds in [('blue', BLUE, (10, 194, 90, 204)),
                                    ('green', GREEN, (198, 90, 246, 108)),
                                    ('under-glass', INSIDE, (119, 194, 150, 204))]:
        area = image.crop(bounds)
        rgb = tuple(int(statistics.median(channel)) for channel in zip(*(
            area.get_flattened_data() if hasattr(area, 'get_flattened_data') else area.getdata())))
        assert rgb == expected
        ys = sorted(.2126*r + .7152*g + .0722*b for count, (r, g, b) in
                    area.getcolors(area.width * area.height) for k in range(count))
        y = statistics.quantiles(ys, n=100, method='inclusive')
        results.append(dict(reference_sha256=REFERENCE, role=role, rgb=hexcode(rgb),
                            x=bounds[0], y=bounds[1], w=area.width, h=area.height,
                            srgb05=round(y[4], 1), srgb50=round(y[49], 1), srgb95=round(y[94], 1)))
    export(out / 'reference-colours.csv', results)


def verify(v):
    target=sha(base / 'build/variants' / ('prism-' + v) / 'checksums.json')
    rows = []

    def probe(directory, shot, box, control, rgb, minimum):
        env = load(directory, 'environment')
        manifest = env['build_manifest']
        assert manifest in (initial, target) and load(directory, 'run')['passed']
        x, y, w, h = box
        img = pic(directory, shot)
        assert 0 <= x <= img.width - w and 0 <= y <= img.height - h and w > 0 and h > 0
        part = img.crop((x, y, x + w, y + h))
        n = color_count(part, rgb)
        result = 'BASELINE' if manifest == initial else ('PASS' if n >= minimum else 'LOW')
        rows.append(dict(run=directory.name, manifest=manifest[:10], gnome=env['gnome'],
                         screen=shot, control=control, target=hexcode(rgb), x=x, y=y, w=w, h=h,
                         pixels_exact=n, pixels_near_4=color_count(part, rgb, 4), min_exact=minimum, status=result))

    def app(d):
        for key in ('material-dark', 'material-light'):
            page=load(d,'bounds')[key]
            assert page['page']=='appearance' and not page.get('fading'), (d, key)
            probe(d, key, page['c']['switch/calendar-visible'], 'switch-on', GREEN, 60)
            probe(d, key, page['c']['theme-style/liquid'], 'selected-tab', BLUE, 100)

    for d in pair('controls', v):
        for mode in ('light', 'dark'):
            key = mode + '-rest'
            boxes = load(d, 'controls')[key]
            probe(d, key, boxes['slider']['slider'], 'volume', BLUE, 60)
            probe(d, key, boxes['quick-toggle-has-menu'][0], 'wifi', BLUE, 600)
    for d in pair('osd-scene', v):
        for item in load(d, 'osd-scenes'):
            if item['name'] not in ('wall', 'light', 'dark', 'ocean'):
                continue
            x, y, w, h = item['bar']
            probe(d, item['name'], [x-item['area'][0], y-item['area'][1], w, h], 'osd', BLUE, 60)
    for d in pair('studio-controls', v):
        app(d)
    for suffix in ('u24', 'u24-10', 'd13', 'u25-10', 'u26-10', 'f45-eds', 'arch-eds'):
        app(evidence / ('prism-studio-controls-' + v + '-' + suffix))

    for d in pair('agenda', v):
        for item in load(d, 'agenda'):
            if item['id'].startswith('liquid') and 'selected' in item:
                # A 36 px ring has about 110 perimeter pixels. Allow for
                # antialiasing at oblique edges, and check today's fill too.
                probe(d, item['id'] + '-event', item['selected'], 'selected-ring', BLUE, 60)
                probe(d, item['id'] + '-event', item['today'], 'today-fill', BLUE, 600)
    export(out / 'colour-coverage.csv', rows)
    for row in rows:
        if row['status'] == 'LOW': print(row)
    assert not any(r['status'] == 'LOW' for r in rows)
    print(len(rows), 'controls including', sum(r['status']=='PASS' for r in rows), 'release targets')


if __name__ == '__main__':
    if len(sys.argv) > 2:
        sample(Path(sys.argv[2]))
    if sys.argv[1] != '--reference-only':
        verify(sys.argv[1])

