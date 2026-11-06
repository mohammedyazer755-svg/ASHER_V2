"""Independent bounded Git/test observations. No shell or model-selected argv."""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import threading
import time

from asher.agent.project_contracts import confined_file
from asher.core.redaction import redact_text


class ScopeViolation(ValueError):
    def __init__(self, paths):
        super().__init__('Changes exceed the approved file scope; tests and retries are blocked')
        self.paths = [redact_text(p)[:512] for p in sorted(paths)[:128]]


@dataclass(frozen=True)
class CommandResult:
    code: int
    output: bytes
    reason: str = ''


def bounded_command(argv, root, token, seconds, *, limit=262144):
    token.raise_if_cancelled()
    if seconds <= 0:
        return CommandResult(-1, b'', 'deadline')
    env = {k: v for k, v in os.environ.items() if k.upper() in {
        'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'PATH', 'PATHEXT', 'COMSPEC', 'SYSTEMDRIVE'}}
    env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull,
               GIT_TERMINAL_PROMPT='0', GIT_OPTIONAL_LOCKS='0', PYTHONDONTWRITEBYTECODE='1')
    process = subprocess.Popen(tuple(argv), cwd=root, env=env, shell=False,
                               stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    output = bytearray()
    overflow = threading.Event()
    def drain():
        try:
            while block := process.stdout.read(4096):
                room = limit - len(output)
                output.extend(block[:max(0, room)])
                if len(block) > room:
                    overflow.set()
                    break
        except (OSError, ValueError):
            pass
    worker = threading.Thread(target=drain, daemon=True)
    worker.start()
    until = time.monotonic() + seconds
    reason = ''
    try:
        while process.poll() is None:
            token.raise_if_cancelled()
            if overflow.is_set() or time.monotonic() >= until:
                reason = 'output_limit' if overflow.is_set() else 'deadline'
                break
            token.wait(.01)
        token.raise_if_cancelled()
    finally:
        if process.poll() is None:
            process.kill()
        process.wait(timeout=2)
        worker.join(.5)
        # If a child inherited stdout, do not block on its pipe lock.
        if not worker.is_alive():
            process.stdout.close()
    if worker.is_alive():
        reason = reason or 'output_incomplete'
    if overflow.is_set():
        reason = 'output_limit'
    return CommandResult(process.returncode, bytes(output), reason)


class GitInspector:
    def __init__(self, profile, token, deadline):
        self.profile, self.token, self.deadline = profile, token, deadline
        self.git = shutil.which('git')
        if not self.git or not Path(self.git).is_absolute():
            raise ValueError('Git is unavailable')

    def read(self, *args, limit=262144):
        result = bounded_command((self.git, '--no-pager', '-c', 'core.fsmonitor=false',
            '-c', 'core.hooksPath=' + os.devnull, '-C', str(self.profile.repo_root), *args),
            self.profile.repo_root, self.token, min(10, self.deadline - time.monotonic()), limit=limit)
        if result.code or result.reason:
            raise ValueError('Git observation failed or exceeded its budget')
        return result.output

    def identity(self):
        root = Path(os.fsdecode(self.read('rev-parse', '--show-toplevel')).strip()).resolve()
        head = self.read('rev-parse', 'HEAD').decode('ascii').strip()
        branch = self.read('symbolic-ref', '--short', 'HEAD').decode('utf-8').strip()
        if root != self.profile.repo_root or branch != self.profile.branch or not re.fullmatch('[0-9a-f]{40,64}', head):
            raise ValueError('Repository/worktree/branch identity mismatch')
        return head

    def reject_filters(self):
        # Git clean/process filters can execute project-controlled shell text
        # even during a read/diff. P07 does not support filtered repositories.
        result = bounded_command((self.git, '-C', str(self.profile.repo_root), 'config', '--includes',
            '--get-regexp', r'^filter\..*\.(clean|smudge|process)$'), self.profile.repo_root,
            self.token, min(5, self.deadline - time.monotonic()), limit=65536)
        if result.reason or result.code not in (0, 1) or result.output:
            raise ValueError('Repository process filters are unsupported; no project command was executed')

    def preflight(self):
        self.reject_filters()
        head = self.identity()
        if self.read('status', '--porcelain=v1', '-z', '--untracked-files=all', '--ignored=matching'):
            raise ValueError('Existing dirty or ignored work requires an isolated clean fixture; nothing was reset')
        for name in self.profile.allowed_files:
            confined_file(self.profile.repo_root, name)
        return head

    def review(self, baseline):
        self.reject_filters()
        if self.identity() != baseline:
            raise ValueError('Agent changed the baseline commit')
        changed = set(filter(None, os.fsdecode(self.read('diff', '--no-ext-diff', '--no-textconv', '--no-renames', '--name-only', '-z', 'HEAD', '--')).split('\x00')))
        for args in [('ls-files', '--others', '--exclude-standard', '-z'),
                     ('ls-files', '--others', '--ignored', '--exclude-standard', '-z')]:
            changed.update(filter(None, os.fsdecode(self.read(*args)).split('\x00')))
        if not changed:
            return {'paths': [], 'fingerprint': '', 'bytes': 0}
        if len(changed) > self.profile.max_files or not changed.issubset(set(self.profile.allowed_files)):
            raise ScopeViolation(changed)
        states = []
        total = 0
        for name in sorted(changed):
            path = confined_file(self.profile.repo_root, name)
            if path.exists() and not path.is_file():
                raise ValueError('Changed path is not a regular file')
            if path.exists() and path.stat().st_size > self.profile.max_changed_bytes - total:
                raise ValueError('Changed-file byte budget exceeded')
            data = path.read_bytes() if path.exists() else b''
            total += len(data)
            if total > self.profile.max_changed_bytes:
                raise ValueError('Changed-file byte budget exceeded')
            states.append(name.encode() + b'\x00' + (b'present' if path.exists() else b'deleted') + hashlib.sha256(data).digest())
        # Disable repository-controlled diff/textconv executables explicitly.
        diff = self.read('diff', '--no-ext-diff', '--no-textconv', '--no-renames', '--binary', 'HEAD', '--',
                         limit=self.profile.max_changed_bytes)
        return {'paths': sorted(changed), 'fingerprint': hashlib.sha256(diff + b''.join(states)).hexdigest(), 'bytes': total}

    def verify_tests(self):
        results = []
        for command in self.profile.test_commands:
            self.token.raise_if_cancelled()
            result = bounded_command(command.argv, self.profile.repo_root, self.token,
                min(command.timeout_seconds, self.deadline - time.monotonic()), limit=65536)
            count = re.search(rb'Ran (\d+) tests? in ', result.output)
            observed = int(count[1]) if count else 0
            results.append({'exit_code': result.code, 'reason': result.reason, 'test_count': observed,
                'passed': result.code == 0 and not result.reason and observed >= command.minimum_tests,
                'output_sha256': hashlib.sha256(result.output).hexdigest()})
            if not results[-1]['passed']:
                break
        return results
