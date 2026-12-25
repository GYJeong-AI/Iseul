"""Bind a verified runtime to the source inputs used by the local builder."""
import hashlib
import json

RUNTIME_DIRS = ('schemas', 'studio', 'resources', 'platform', 'shell', 'adapters')
CRATES = ('engine', 'media', 'planner')
FIXED = ('metadata.json', 'extension.js', 'prefs.js', 'LICENSE', 'THIRD_PARTY_NOTICES.md',
         'tsconfig.json', 'package.json', 'media/build.rs', 'planner/NOTICES.txt',
         'tools/build.py', 'tools/release_inputs.py')
RECEIPT = 'release-inputs.json'


def fingerprint(root):
    """Exclude local compiler products. Include Rust, TS, CSS and native inputs."""
    paths = [root / item for item in FIXED]
    dirs = [root / name for name in RUNTIME_DIRS]
    for name in CRATES:
        dirs.append(root / name / 'src')
        paths.extend(root / name / f for f in ('Cargo.toml', 'Cargo.lock'))
    for directory in dirs:
        if directory.is_symlink() or not directory.is_dir():
            raise ValueError(f'Unsafe build input: {directory}')
        for f in directory.rglob('*'):
            if f.is_symlink():
                raise ValueError(f'Symlink in build inputs: {f}')
            if f.is_dir() or '__pycache__' in f.parts or f.suffix in {
                    '.pyc', '.compiled', '.log', '.tmp', '.so'}:
                continue
            paths.append(f)
    digest = hashlib.sha256()
    for p in sorted(paths):
        if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(root.resolve()):
            raise ValueError(f'Invalid build input: {p}')
        digest.update(p.relative_to(root).as_posix().encode() + b'\0')
        digest.update(hashlib.sha256(p.read_bytes()).digest())
    return digest.hexdigest()


def stamp(root, runtime):
    return {'source': fingerprint(root), 'runtime': runtime}


def require_match(root, runtime, receipt):
    if receipt.is_symlink() or not receipt.is_file() or json.loads(receipt.read_bytes()) != stamp(root, runtime):
        raise ValueError('Runtime and source differ or receipt missing. Run tools/build.py again.')
