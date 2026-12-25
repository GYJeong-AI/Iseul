"""An optional A/B experiment on a private *copy* of Blur my Shell 78.

Never import this from the application or its deployment code. The installed
extension is outside the scope of Iseul. Refuse unknown code even in the lab.
"""
import hashlib
import os
from pathlib import Path
import re

MODULE='components/applications/window_geometry.js'
EXPECTED='ba2fb22cd55e8a4042df9bfcffe4a911c64ca0b2502fd46100181103aaf55c0d'
ORIGINAL="""    const pivot_x = window_actor.pivot_point.x * window_actor.width;
    const pivot_y = window_actor.pivot_point.y * window_actor.height;"""
PIVOT="""    // At unit scale both pivot terms cancel. Avoid boxed point copies.
    const pivot = scale_x === 1 && scale_y === 1 ? null : window_actor.pivot_point;
    const pivot_x = pivot ? pivot.x * window_actor.width : 0;
    const pivot_y = pivot ? pivot.y * window_actor.height : 0;"""


def transform(code):
    if hashlib.sha256(code).hexdigest()!=EXPECTED:
        raise ValueError('Unexpected BMS geometry module in the private copy')
    text=code.decode()
    if text.count(ORIGINAL)!=1:
        raise ValueError('Unexpected geometry block')
    return text.replace(ORIGINAL,PIVOT).encode()


def experiment(lab):
    if not re.fullmatch('dwn-lab-[a-z0-9_]{8}',lab.name) or lab.parent!=Path('/tmp'):
        raise ValueError('Only a temporary test copy is allowed')
    path=lab/'data/gnome-shell/extensions/blur-my-shell@aunetx'/MODULE
    if path!=path.resolve(strict=True) or not path.is_file():
        raise ValueError('Not a private test copy')
    stat=path.lstat()
    if stat.st_uid!=os.getuid() or stat.st_nlink!=1 or lab.stat().st_mode & 0o077:
        raise ValueError('Invalid temporary lab or linked module')
    updated=transform(path.read_bytes())
    with path.with_suffix('.new').open('xb') as stream:
        stream.write(updated)
    path.with_suffix('.new').replace(path)
    return hashlib.sha256(path.read_bytes()).hexdigest()
