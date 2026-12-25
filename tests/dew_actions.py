#!/usr/bin/python3
"""Read-only AT-SPI snapshots on a disposable desktop and offline UI checks.

Use --probe only from dew_actions.js. The test uses a virtual keyboard and
pointer, with window-manager commands for focus, frame size and unminimize.
The separate report path needs only captured artifacts.
"""
import argparse
import json
import os
from pathlib import Path
import sys


def private_probe():
    import gi
    from gi.repository import Gio
    lab = Path(os.environ['DWN_LAB'])
    if not (lab.parent == Path('/tmp') and lab.name.startswith('dwn-lab-')
            and Path.home() == lab/'user' and Path(os.environ['XDG_RUNTIME_DIR']) == lab/'runtime'
            and os.environ.get('DWN_PRIVATE_DAEMON') == '1'
            and os.environ.get('DBUS_SESSION_BUS_ADDRESS', '').startswith('unix:path='+str(lab/'session-bus'))
            and (lab/'session-bus').is_socket()):
        raise RuntimeError('This test only reads the isolated accessibility broker')
    bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
    address = bus.call_sync('org.a11y.Bus', '/org/a11y/bus', 'org.a11y.Bus', 'GetAddress',
                            None, None, 0, 1800, None).unpack()[0]
    if not address.startswith('unix:path='+str(lab/'runtime')+'/'):
        raise RuntimeError('Unexpected accessibility address')
    os.environ['AT_SPI_BUS_ADDRESS'] = address
    gi.require_version('Atspi', '2.0')
    from gi.repository import Atspi, GLib
    Atspi.init()
    Atspi.set_timeout(650, 850)
    rows = []
    visited = 0

    def visit(node, depth=0):
        nonlocal visited
        if not node or depth > 25 or visited >= 800:
            return
        visited += 1
        try:
            role = node.get_role_name()
            state = node.get_state_set()
            if state.contains(Atspi.StateType.DEFUNCT):
                return
            name = (node.get_name() or '')[:96]
            flags = {n.lower() for n in ('SHOWING', 'VISIBLE', 'FOCUSED', 'SELECTED', 'ACTIVE',
                                          'CHECKED', 'EXPANDED', 'ENABLED', 'PRESSED')
                     if state.contains(getattr(Atspi.StateType, n))}
            # Do not descend into web page contents or hidden menu subtrees.
            if role in ('menu', 'menu bar', 'popup menu') and not flags & {'showing', 'expanded'}:
                return
            visible = flags & {'showing', 'focused', 'selected', 'expanded', 'active'}
            if visible and (name or role in ('page tab', 'text', 'entry', 'popup menu', 'menu',
                                             'combo box', 'toolbar', 'push button') or 'focused' in flags):
                row = {'role': role, 'name': name, 'flags': sorted(flags)}
                if node.get_component_iface():
                    rect = node.get_extents(Atspi.CoordType.WINDOW)
                    if rect.width > 0 and rect.height > 0:
                        row['box'] = [rect.x, rect.y, rect.width, rect.height]
                rows.append(row)
            if role in ('document web', 'document frame', 'embedded', 'document text', 'password text'):
                return
            for i in range(min(node.get_child_count(), 120)):
                visit(node.get_child_at_index(i), depth+1)
        except GLib.Error:
            # A popup may close between two queries.
            return
    try:
        desk = Atspi.get_desktop(0)
        for i in range(desk.get_child_count()):
            app = desk.get_child_at_index(i)
            if app and 'firefox' in (app.get_name() or '').lower():
                visit(app)
    finally:
        Atspi.exit()
    return {'visited': visited, 'rows': rows}


def dot_centers(image):
    """Detect the visible traffic lights in the browser's own cropped frame."""
    colors = ('yellow', 'green', 'red')
    hits = {c: [] for c in colors}
    pix = image.load()
    for y in range(5, min(41, image.height)):
        for x in range(max(0, image.width-157), image.width-5):
            r, g, b = pix[x, y][:3]
            if r >= 170 and r-g > 72 and r-b > 72:
                hits['red'].append((x, y))
            elif g >= 126 and g-r > 70 and g-b > 56:
                hits['green'].append((x, y))
            elif r >= 174 and g >= 119 and r-b > 94 and g-b > 58 and r-g > 22:
                hits['yellow'].append((x, y))
    out = {}
    for c in colors:
        if len(hits[c]) < 34:
            return {}
        xx, yy = zip(*hits[c])
        if max(xx)-min(xx) > 20 or max(yy)-min(yy) > 20:
            return {}
        out[c] = [round((max(x)+min(x))/2) for x in (xx, yy)]
    if not (out['yellow'][0] < out['green'][0] < out['red'][0]
            and max(y for _, y in out.values())-min(y for _, y in out.values()) < 2):
        return {}
    return out


def geometry(rows):
    """Record keyboard and pointer targets, not all the transient popup nodes."""
    result = {}
    for name in ('initial', 'url', 'pin', 'unpin', 'new-tab', 'move-tab', 'group',
                 'vertical', 'horizontal'):
        targets = []
        for item in rows.get(name, {}).get('atspi', {}).get('rows', []):
            role, label, rect = item['role'], item['name'], item.get('box')
            if not rect:
                continue
            if role in ('page tab', 'combo box') or (role == 'button' and label in
                    ('Minimize', 'Maximize', 'Close', 'Close tab', 'Back', 'Forward',
                     'Reload', 'Extensions', 'Firefox')):
                targets.append([role, label, *rect])
        result[name] = sorted(targets)
    return result


def report(root, baseline=None):
    from PIL import Image, ImageChops
    log = json.loads((root/'dew-actions.json').read_bytes())
    rows = {row['tag']: row for row in log['rows']}
    findings = []

    def add(tag, state, details):
        result = 'NOT_RUN' if state is None else 'PASS' if state else 'FAIL'
        findings.append({'test': tag, 'status': result, 'detail': details})

    def frame(name, directory=root, table=rows, bounds=None):
        row = table[name]
        image = Image.open(directory/('action-'+name+'.png')).convert('RGB')
        x, y, w, h = bounds or row['frame']
        left, top = row['region'][:2]
        return image.crop((x-left, y-top, x-left+w, y-top+h))

    def changed(old, new, threshold=16):
        r, g, b = ImageChops.difference(old, new).split()
        return sum(ImageChops.lighter(r, ImageChops.lighter(g, b)).histogram()[threshold:])

    def compare(name, before, after, area, minimum=None, maximum=None):
        if before not in rows or after not in rows:
            add(name, None, 'capture missing')
            return
        old, new = frame(before), frame(after)
        if old.size != new.size:
            add(name, False, 'stage size changed')
            return
        box = area(old)
        n = changed(old.crop(box), new.crop(box))
        add(name, n >= minimum if minimum is not None else n <= maximum,
            {'changed_by_16_or_more': n, 'minimum': minimum, 'maximum': maximum,
             'region': box, 'pair': [before, after]})

    for event in log['results']:
        tag = event['tag']
        pressed = tag.removesuffix(' via pointer')+'-pressed'
        if tag.endswith(' via pointer') and not rows.get(pressed, {}).get('windows'):
            add(tag, None, 'no browser window at press')
        else:
            add(tag, event.get('ok'), event['detail'])

    def accessible(tag, role, flag):
        return [n['name'] for n in rows.get(tag, {}).get('atspi', {}).get('rows', [])
                if n['role'] == role and flag in n['flags']]

    for tag, role, flag, label in [
        ('tab-menu', 'menu item', 'enabled', 'Pin Tab'),
        ('pin-menu', 'menu item', 'enabled', 'Unpin Tab'),
        ('bookmark', 'entry', 'focused', 'Name'),
        ('group-editor', 'entry', 'focused', 'Name'),
        ('group', 'button', 'expanded', 'dew'),
        ('vertical-menu', 'menu item', 'enabled', 'Turn off Vertical Tabs'),
    ]:
        names = accessible(tag, role, flag)
        observed = rows.get(tag, {}).get('atspi', {}).get('rows')
        add(f'{tag} {label} {flag}', label in names if observed else None,
            {'role': role, 'matching_nodes': names.count(label)})

    run = root/'run.json'
    complete = run.is_file() and json.loads(run.read_bytes()).get('passed') and 'close-pressed' in rows
    add('Session completed and reached Close', bool(complete), len(rows))
    initial = dot_centers(frame('initial')) if 'initial' in rows else {}
    add('Three distinct titlebar dots', bool(initial) if 'initial' in rows else None, initial)
    # Firefox's AT-SPI coordinate system includes the Wayland shadow.
    # Check each dot against the observed target, not a nominal icon size.
    starts = json.loads((root/'dew.json').read_bytes())['starts']
    buttons = [n for n in rows.get('initial', {}).get('atspi', {}).get('rows', [])
               if n['role'] == 'button' and n.get('box') and 'enabled' in n['flags']]
    hits = []
    if starts and initial and buttons:
        x0, y0 = starts[0]['actor'][:2]
        x1, y1 = starts[0]['bounds'][:2]
        for color in ('yellow', 'green', 'red'):
            cx, cy = initial[color]
            hits.append([b['name'] for b in buttons for x, y, w, h in [b['box']]
                         if x <= cx+x1-x0 < x+w and y <= cy+y1-y0 < y+h])
    add('Dots align with separate active targets',
        hits == [['Minimize'], ['Maximize'], ['Close']] if hits else None, hits)
    if initial and 'downloads' in rows:
        inactive = frame('downloads')
        colors = [inactive.getpixel(pos) for pos in initial.values()]
        add('Inactive controls use neutral color', all(max(rgb)-min(rgb) <= 10 and
            145 <= min(rgb) <= 160 for rgb in colors), colors)
    else:
        add('Inactive controls use neutral color', None, 'missing captures or control locations')
    private = next((box for title, box in rows.get('private', {}).get('windows', [])
                    if 'private' in title.lower()), None)
    private_dots = dot_centers(frame('private', bounds=private)) if private else {}
    add('Private window retains control layout',
        private_dots == initial if private and initial else None, private_dots)
    compare('Wheel changed page content', 'initial', 'scroll',
            lambda im: (20, 141, im.width-20, im.height-12), 1200)
    compare('Ctrl+Home restored page', 'initial', 'page-top',
            lambda im: (20, 141, im.width-20, im.height-12), maximum=0)
    compare('URL suggestions visible', 'initial', 'suggestions',
            lambda im: (130, 97, im.width-130, min(280, im.height)), 1500)
    compare('Application menu opens', 'initial', 'menu',
            lambda im: (im.width-310, 112, im.width-22, 390), 5200)
    compare('Bookmarks sidebar opens', 'initial', 'sidebar',
            lambda im: (4, 126, 210, im.height-20), 4200)
    compare('Context menu opens', 'initial', 'context',
            lambda im: (im.width//3-35, 176, im.width-15, im.height-12), 3200)
    compare('Pin changes tab footprint', 'initial', 'pin', lambda im: (15, 4, 375, 39), 270)
    compare('New group label in tab strip', 'new-tab', 'group', lambda im: (24, 3, 680, 40), 420)
    compare('Vertical tabs change browser strip', 'initial', 'vertical',
            lambda im: (4, 0, 640, 86), 1900)
    for name, color in [('minimize', 'yellow'), ('maximize', 'green'),
                        ('restore', 'green'), ('close', 'red')]:
        normal = 'maximized' if name == 'restore' else 'controls'
        dots = dot_centers(frame(normal)) if normal in rows else {}
        if color not in dots or not all(rows.get(name+'-'+s, {}).get('windows')
                                        for s in ('hover', 'pressed')):
            for phase in ('hover', 'press'):
                add(name+' '+phase, None, 'control not located')
            continue
        x, y = dots[color]
        box = (x-7, y-7, x+8, y+8)
        compare(name+' hover', normal, name+'-hover', lambda im: box, 18)
        compare(name+' press', name+'-hover', name+'-pressed', lambda im: box, 18)

    if baseline:
        env = json.loads((root/'environment.json').read_bytes())
        previous = json.loads((baseline/'environment.json').read_bytes())
        keys = ('browser_rootfs', 'browser_version', 'snap_binary', 'snap_revision',
                'monitor', 'scheme', 'scale', 'display_scale', 'text_scale', 'gnome',
                'native_gl', 'browser_nvidia', 'blur', 'compositor', 'dew_plan')
        mismatch = [k for k in keys if env.get(k) != previous.get(k)]
        prior = json.loads((baseline/'dew-actions.json').read_bytes())
        mismatch.extend(k for k in ('initial', 'screen') if prior[k] != log[k])
        matched = (not mismatch and previous.get('dew_group') == 'aurora'
                   and env.get('dew_group') == 'iseul')
        add('Comparable Aurora and Iseul sessions', matched, {
            'mismatch': mismatch, 'baseline': baseline.name, 'current': root.name})
        if matched:
            previous_rows = {row['tag']: row for row in prior['rows']}
            old, new = geometry(previous_rows), geometry(rows)
            for name, targets in old.items():
                changed_boxes = [r for r in targets if r not in new[name]]
                added_boxes = [r for r in new[name] if r not in targets]
                add('Unchanged control geometry '+name,
                    targets == new[name] if targets and new[name] else None,
                    {'count': len(targets), 'removed': changed_boxes, 'added': added_boxes})
            # Compare local fixture and chrome separately. Exclude rounded
            # corners which may include the moving Shell desktop behind them.
            if 'initial' in rows and 'initial' in previous_rows:
                before = frame('initial', baseline, previous_rows)
                after = frame('initial')
                # The initial page has no navigation history. Its Back
                # button is visible and deliberately disabled.
                nodes = rows['initial'].get('atspi', {}).get('rows', [])
                back = next((n.get('box') for n in nodes if n['role'] == 'button'
                             and n['name'] == 'Back' and 'showing' in n['flags']), None)
                if not back or not starts:
                    add('Toolbar comparison', None, 'cannot locate toolbar')
                else:
                    edge = back[1]+back[3] - (starts[0]['bounds'][1]-starts[0]['actor'][1])
                    for label, box in [('browser chrome', (12, 0, after.width-12, edge)),
                                       ('fixture', (0, edge+1, after.width, after.height-8))]:
                        a, b = before.crop(box), after.crop(box)
                        diff = ImageChops.difference(a, b)
                        n = changed(a, b, threshold=1)
                        add('Initial '+label+' identical pixels', n == 0,
                            {'different_pixels': n, 'box': box, 'bounds': diff.getbbox()})
            if 'private-rest' in rows or 'private-rest' in previous_rows:
                paired={}
                for step in ['private-menu-hover','private-rest','maximize-rest']:
                    captures=[]
                    for folder,table in [(baseline,previous_rows),(root,rows)]:
                        if step not in table:continue
                        where=None
                        if step.startswith('private'):
                            where=next((box for title,box in table[step]['windows']
                                        if 'private' in title.lower()),None)
                            if where is None:continue
                        image=frame(step,folder,table,bounds=where)
                        # Native toolbar plus scrollbar at the right of the page.
                        box=(image.width-158,4,image.width,85 if where else 225)
                        captures.append(image.crop(box))
                    if len(captures)==2:
                        paired[step]=captures
                        num=changed(*captures,threshold=9)
                        add('Settled comparison '+step,num==0,
                            {'deltaAbove8':num,'any':changed(*captures,threshold=1),'region':box})
                    else:
                        add('Settled comparison '+step,None,'missing capture')
                if 'private-menu-hover' in paired and 'private-rest' in paired:
                    counts=[changed(a,b) for a,b in zip(paired['private-menu-hover'],paired['private-rest'])]
                    add('Explicit private menu hover transition',min(counts)>60,counts)
    for key in ('PASS', 'FAIL', 'NOT_RUN'):
        print(key, sum(r['status'] == key for r in findings))
    for item in findings:
        if item['status'] != 'PASS':
            print(item)
    (root/'dew-ui-checks.json').write_text(json.dumps(findings, indent=2, ensure_ascii=False)+'\n')
    return all(row['status'] == 'PASS' for row in findings)


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--probe', action='store_true')
    parser.add_argument('--baseline', type=Path, help='Matching Aurora actions directory')
    parser.add_argument('root', nargs='?', type=Path)
    args = parser.parse_args()
    if args.probe:
        print(json.dumps(private_probe(), ensure_ascii=False))
    elif args.root:
        sys.exit(0 if report(args.root, args.baseline) else 1)
    else:
        parser.error('A capture directory is required')
