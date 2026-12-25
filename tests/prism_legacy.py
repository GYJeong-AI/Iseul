"""Check Ubuntu 24.04 Shell's old notification sections against a stock control.

The old build's failed run is deliberately retained for the comparison plate.
Only a failure matching the measured missing-time problem is accepted here.
"""
from pathlib import Path
import sys
from prism_visual import evidence, initial, load, base
from prism_audit import sha, out
from compare_release import export


def verify(v, control='in-u24-stock'):
    target = sha(base / 'build/variants' / ('prism-' + v) / 'checksums.json')
    rows = []
    widths = None
    states = set()
    before = evidence / 'prism-message-ink-v1-u24-timed'
    after = evidence / ('prism-message-ink-' + v + '-u24-fix')
    env = load(before, 'environment')
    for kind, folder in [('stock', evidence / ('prism-message-ink-' + control)),
                         ('before', before), ('after', after)]:
        config, result = load(folder, 'environment'), load(folder, 'run')
        for key in ['monitor', 'scale', 'display_scale', 'wall', 'scheme', 'text_scale',
                    'native_gl', 'x11', 'second', 'rootfs', 'gnome', 'case']:
            assert env[key] == config[key], (folder, key)
        assert config['stock'] == (kind == 'stock') and config['gnome'] == 'GNOME Shell 46.0'
        if kind == 'before':
            assert config['build_manifest'] == initial
            assert not result['passed'] and result['error'].startswith('Check failed: missing classic-light-single date,')
        else:
            assert result['passed']
            if kind == 'after':
                assert config['build_manifest'] == target
        for item in load(folder, 'message-actors'):
            key, trail = item['key'], item['trail']
            count = 3 if '-list' in key else 1
            def box_widths(name):
                return [a['box'][2] for a in trail if a['name'] == name and a['mapped']]
            section, = box_widths('NotificationSection')
            cards, labels = box_widths('NotificationMessage'), box_widths('TimeLabel')
            assert len(cards) == len(labels) == count
            if kind == 'stock':
                assert section == cards[0] > 300 and labels[0] > 12
                widths = (section, cards[0], labels[0])
            if kind == 'before':
                assert section >= 2**31 and max(cards + labels) <= 1
                if not key.endswith('-later'):
                    states.add(key)
            else:
                assert all((section, card, date) == widths for card, date in zip(cards, labels))
                if kind == 'after':
                    states.remove(key)
            rows.append(dict(run=folder.name, condition=kind, state=key, items=count,
                             section_px=section, min_card_px=min(cards), min_label_px=min(labels),
                             status='FAIL' if kind == 'before' else 'PASS'))
    assert not states
    export(out / 'notification-46.csv', rows)
    return [before, after]


if __name__ == '__main__':
    verify(sys.argv[1], *sys.argv[2:])

