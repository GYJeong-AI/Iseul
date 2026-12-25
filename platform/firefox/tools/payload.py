"""Canonical bytes shared by the Iseul preview, review and transaction.

The public app version is independent of the theme. Match the exact staged
tree (including added/removed files and the generated import list) against
the *validated* install manifest. Never infer that an edited profile is
safe to replace from a difference with the bundle.
"""
import hashlib
import os
from pathlib import Path
from .safety import read_regular

_REQUIRED = frozenset({
    "userChrome.css", "modules/buttons.css", "modules/colors.css",
    "modules/glass.css", "modules/top.css", "modules/transparency.css",
    "icons/close.svg", "icons/restore.svg", "icons/minimize.svg", "icons/maximize.svg",
})


ORIGINAL_CSS = '../.aurora-firefox/original-chrome/userChrome.css'


def css_alias(names):
    """A file in chrome/ keeps the user's original base URI for every @import.
    Pick an unused sibling without interpreting file names as CSS syntax.
    """
    for n in range(len(names)+1):
        alias = '.iseul-original' + (f'-{n}' if n else '') + '.css'
        if alias not in names:
            return alias
    raise ValueError('Could not place preserved Firefox stylesheet')


def wrapper(old_css, transparent, glass, *, names=()):
    if transparent and glass:
        raise ValueError("Conflicting Firefox modes")
    lines = ['/* Aurora Firefox: preserved original first, Aurora second. */']
    if old_css:
        # Importing the backup directly changes the base of ../ references.
        alias = css_alias(names)
        lines.append(f'/* {alias} points to {ORIGINAL_CSS} */')
        lines.append(f'@import url("{alias}");')
    lines.append('@import url("aurora/userChrome.css");')
    if transparent:
        lines.append('@import url("aurora/modules/transparency.css");')
    if glass:
        lines.append('@import url("aurora/modules/glass.css");')
    return ('\n'.join(lines) + '\n').encode()


def assets(root, *, installed=False):
    """Read each file once without following links. A prior installation
    is checked against its own manifest, not today's required assets.
    """
    root = Path(root)
    if root.is_symlink() or not root.is_dir():
        raise ValueError("Missing Aurora theme directory")
    hashes = {}

    def scan(directory, prefix):
        with os.scandir(directory) as entries:
            for entry in entries:
                name = prefix + entry.name
                if entry.is_dir(follow_symlinks=False):
                    before = len(hashes)
                    scan(entry.path, name + '/')
                    if len(hashes) == before:
                        raise ValueError("Empty theme directory")
                elif entry.is_file(follow_symlinks=False):
                    data = read_regular(entry.path, private=installed)
                    if not installed and name in _REQUIRED and not data.strip():
                        raise ValueError("Empty theme resource")
                    hashes[name] = hashlib.sha256(data).hexdigest()
                else:
                    raise ValueError("Invalid theme resource")
    scan(root, '')
    if not hashes or (not installed and not _REQUIRED <= hashes.keys()):
        raise ValueError("Incomplete Aurora theme")
    return {'aurora/' + name: value for name, value in hashes.items()}


def expected(root, old_css, transparent, glass, *, resources=None, names=()):
    result = assets(root) if resources is None else resources.copy()
    result['userChrome.css'] = hashlib.sha256(wrapper(old_css, transparent, glass, names=names)).hexdigest()
    return result
