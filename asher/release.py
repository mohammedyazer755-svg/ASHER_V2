"""Release metadata and fail-closed public-artifact inventory (no profile access)."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re
import stat


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def artifact_manifest(root):
    root = Path(root)
    if not root.is_dir() or root.is_symlink() or getattr(root.lstat(), 'st_file_attributes', 0) & 0x400:
        raise ValueError('Artifact root must be an ordinary directory')
    denied_parts = {'recordings', 'screenshots', 'evaluations', 'profiles', 'logs', '.git', '.venv'}
    denied_names = {'voice_contacts.json', 'memory.json', 'history.json', 'audit.jsonl'}
    denied_suffixes = {'.db', '.sqlite', '.sqlite3', '.db-wal', '.db-shm', '.wav', '.flac', '.mp3', '.pt', '.pth', '.pkl', '.joblib'}
    files = []
    for path in sorted(root.rglob('*')):
        info = path.lstat()
        if stat.S_ISLNK(info.st_mode) or getattr(info, 'st_file_attributes', 0) & 0x400:
            raise ValueError('Artifact contains a link/reparse point')
        if not path.is_file():
            continue
        relative = path.relative_to(root).as_posix()
        parts = {part.lower() for part in path.relative_to(root).parts}
        name = path.name.lower()
        public_model = any(prefix in '/' + relative.lower() for prefix in
                           ('/openwakeword/resources/', '/faster_whisper/assets/'))
        if (parts & denied_parts or name in denied_names or name.startswith('.env')
                or path.suffix.lower() in denied_suffixes
                or (path.suffix.lower() == '.onnx' and not public_model)):
            raise ValueError('Artifact contains a prohibited private/runtime file')
        if path.suffix.lower() in {'.json', '.jsonl', '.txt', '.md', '.yaml', '.yml', '.pem'} and info.st_size <= 2 * 1024 * 1024:
            content = path.read_text(encoding='utf-8', errors='replace')
            if re.search(r'\b(?:sk-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,})\b|-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----', content):
                raise ValueError('Artifact contains a credential-like value')
        files.append({'path': relative, 'bytes': info.st_size, 'sha256': sha256(path)})
    if not files:
        raise ValueError('Artifact is empty')
    return {'schema_version': 1, 'files': files, 'total_bytes': sum(item['bytes'] for item in files)}


def smoke_report(controller, path):
    """Offline deterministic smoke through production policy, no models or devices."""
    monitor = controller._desktop_monitor
    monitoring = bool(monitor and monitor.registered and not monitor.stopping.is_set()
                      and not controller.desktop_blocked)
    results = []
    if monitoring:
        session = controller.create_owner_session()
        reply = controller.handle_text('what time is it', session)
        results = [update.result for update in reply.updates if update.result is not None]
    ok = bool(monitoring and results and all(result.success for result in results) and controller.config.dry_run)
    report = {'schema_version': 1, 'check': 'deterministic-text-fallback', 'passed': ok,
              'dry_run': controller.config.dry_run, 'session_monitor': monitoring,
              'model_required': False, 'microphone_opened': False,
              'outcomes': [result.outcome.value for result in results]}
    # Explicit output only; never copy reply text, history, profile or credentials.
    output = Path(path)
    with output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2)
    return 0 if ok and controller.config.dry_run else 1
