"""Explicit private SQLite/catalog backup; restore only into a NEW profile.

Close ASHER before backup/upgrade. Models, recordings and audit/history files
outside SQLite stay in their original profile and are never deleted or uploaded.
"""
from pathlib import Path
from contextlib import closing
import argparse
import json
import shutil
import sqlite3
import sys
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asher.release import sha256

ALLOWED = frozenset({'asher.db', 'apps.json'})


def ordinary(path):
    if path.is_symlink() or getattr(path.lstat(), 'st_file_attributes', 0) & 0x400:
        raise ValueError('Linked profile/backup paths are unsupported')


def check_database(path):
    with closing(sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)) as db:
        if db.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise ValueError('Database integrity check failed')


def backup(source, destination):
    source, destination = Path(source), Path(destination)
    ordinary(source)
    if not source.is_dir() or not (source / 'asher.db').is_file():
        raise ValueError('Existing profile database required')
    if destination.resolve().is_relative_to(source.resolve()):
        raise ValueError('Backup must be outside the active profile')
    for name in ('asher.db', 'asher.db-wal', 'asher.db-shm', 'apps.json'):
        path = source / name
        if path.exists() or path.is_symlink():
            ordinary(path)
            if path.stat().st_size > 512 * 1024 * 1024:
                raise ValueError('Backup input exceeds 512 MiB budget')
    destination.mkdir(parents=True, exist_ok=False)
    started = time.monotonic()
    def progress(*_):
        if time.monotonic() - started > 30:
            raise TimeoutError('Profile backup exceeded time budget')
    with closing(sqlite3.connect((source / 'asher.db').resolve().as_uri() + '?mode=ro', uri=True)) as src:
        with closing(sqlite3.connect(destination / 'asher.db')) as dst:
            src.backup(dst, pages=100, progress=progress)
    check_database(destination / 'asher.db')
    if (source / 'apps.json').is_file():
        shutil.copyfile(source / 'apps.json', destination / 'apps.json')
    manifest = {'schema_version': 1, 'scope': 'private SQLite and app catalog only',
                'files': {p.name: sha256(p) for p in destination.iterdir() if p.name in ALLOWED}}
    (destination / 'backup-manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')


def restore(source, destination):
    source, destination = Path(source), Path(destination)
    ordinary(source)
    ordinary(source / 'backup-manifest.json')
    manifest = json.loads((source / 'backup-manifest.json').read_text(encoding='utf-8'))
    files = manifest['files']
    if manifest.get('schema_version') != 1 or 'asher.db' not in files or not set(files) <= ALLOWED:
        raise ValueError('Unsupported backup manifest')
    for name, digest in files.items():
        path = source / name
        ordinary(path)
        if sha256(path) != digest:
            raise ValueError('Backup integrity mismatch')
    check_database(source / 'asher.db')
    destination.mkdir(parents=True, exist_ok=False)  # never replace an active profile
    for name in files:
        shutil.copyfile(source / name, destination / name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('backup', 'restore'))
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--destination', type=Path, required=True)
    args = parser.parse_args()
    try:
        (backup if args.mode == 'backup' else restore)(args.source, args.destination)
    except Exception as error:
        print('Private profile operation failed:', type(error).__name__, file=sys.stderr)
        return 1
    print('Private profile operation completed locally; no content printed or uploaded.')
    return 0


if __name__ == '__main__': raise SystemExit(main())
