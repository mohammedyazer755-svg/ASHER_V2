"""Trusted project configuration and a capability-gated agent-neutral port."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from pathlib import Path, PurePosixPath
from typing import Protocol
import os
import re
import sys

from asher.core.cancellation import CancellationToken
from asher.types import RiskLevel


def relative_path(value: str) -> str:
    if not isinstance(value, str) or not value or '\\' in value or ':' in value or '\x00' in value:
        raise ValueError('Use a plain repository-relative path')
    path = PurePosixPath(value)
    if path.is_absolute() or any(p in ('', '.', '..') for p in value.split('/')):
        raise ValueError('Path traversal is not permitted')
    if any(p.endswith((' ', '.')) for p in path.parts):
        raise ValueError('Ambiguous Windows path')
    if any(ord(c) < 32 or c in '<>"|?*' for c in value) or any(
        re.fullmatch(r'(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])', p.split('.')[0], re.I) for p in path.parts
    ):
        raise ValueError('Unsupported Windows filename')
    return path.as_posix()


def confined_file(root: Path, name: str) -> Path:
    name = relative_path(name)
    path = root.joinpath(*PurePosixPath(name).parts)
    if not path.resolve().is_relative_to(root):
        raise ValueError('Path leaves the project root')
    current = path
    while current != root:
        if current.exists() or current.is_symlink():
            info = current.lstat()
            if current.is_symlink() or getattr(info, 'st_file_attributes', 0) & 0x400:
                raise ValueError('Reparse points are not allowed in project paths')
            if current.is_file() and info.st_nlink != 1:
                raise ValueError('Hard-linked project files are not supported')
        current = current.parent
    return path


@dataclass(frozen=True)
class TestCommand:
    """P07 supports a deliberately narrow approved unittest invocation."""
    argv: tuple[str, ...]
    timeout_seconds: float = 15
    minimum_tests: int = 1

    def __post_init__(self):
        expected = (str(Path(sys.executable).resolve()), '-B', '-m', 'unittest',
                    'discover', '-s', 'tests', '-p', 'test_*.py')
        if tuple(self.argv) != expected:
            raise ValueError('Command is outside the supported test-command allowlist')
        if not 0 < self.timeout_seconds <= 60 or not 1 <= self.minimum_tests <= 10000:
            raise ValueError('Invalid test budget')
        object.__setattr__(self, 'argv', tuple(self.argv))

    @classmethod
    def unittest(cls, **kwargs):
        return cls((str(Path(sys.executable).resolve()), '-B', '-m', 'unittest',
                    'discover', '-s', 'tests', '-p', 'test_*.py'), **kwargs)


@dataclass(frozen=True)
class ProjectProfile:
    profile_id: str
    repo_root: Path
    branch: str
    worktree: Path
    allowed_files: tuple[str, ...]
    test_commands: tuple[TestCommand, ...]
    protected_paths: tuple[str, ...] = ('.git', '.env', '.gitignore', '.gitattributes', '.gitmodules', 'tests')
    adapter: str = 'mock'
    risk_limit: RiskLevel = RiskLevel.SENSITIVE
    wall_seconds: float = 60
    max_retries: int = 0
    max_changed_bytes: int = 262144
    max_files: int = 32
    allow_cloud: bool = False

    def __post_init__(self):
        root = Path(self.repo_root).resolve(strict=True)
        if not root.is_dir() or root != Path(os.path.abspath(self.repo_root)) or Path(self.worktree).resolve(strict=True) != root:
            raise ValueError('Use the canonical existing repository worktree')
        if not re.fullmatch(r'[a-zA-Z0-9_-]{1,64}', self.profile_id) or not self.branch or len(self.branch) > 150:
            raise ValueError('Invalid project identity')
        if self.risk_limit != RiskLevel.SENSITIVE or self.adapter not in {'mock', 'codex', 'antigravity'}:
            raise ValueError('Unsupported project adapter or risk ceiling')
        if type(self.allow_cloud) is not bool or (self.adapter != 'mock' and not self.allow_cloud):
            raise ValueError('Live coding requires explicit cloud consent in the trusted profile')
        if not 0 < self.wall_seconds <= 120 or not 0 <= self.max_retries <= 2:
            raise ValueError('Invalid project time/retry budget')
        if not 1 <= self.max_files <= 128 or not 1 <= self.max_changed_bytes <= 1048576:
            raise ValueError('Invalid project resource budget')
        if not self.allowed_files or len(self.allowed_files) > self.max_files or not 1 <= len(self.test_commands) <= 4:
            raise ValueError('Explicit paths and verification commands are required')
        if not all(isinstance(c, TestCommand) for c in self.test_commands):
            raise ValueError('Verification commands must use the validated command contract')
        required = {'.git', '.env', '.gitignore', '.gitattributes', '.gitmodules', 'tests'}
        protected = tuple(sorted(required | {relative_path(p).casefold() for p in self.protected_paths}))
        allowed = tuple(relative_path(p) for p in self.allowed_files)
        if len(set(p.casefold() for p in allowed)) != len(allowed):
            raise ValueError('Duplicate or case-ambiguous allowed paths')
        for name in allowed:
            if any(name.casefold() == p or name.casefold().startswith(p + '/') for p in protected):
                raise ValueError('Allowed file overlaps protected paths')
            if any(part.casefold().startswith('.env') or part.casefold() in {'credentials', 'secrets', '__pycache__'} for part in PurePosixPath(name).parts):
                raise ValueError('Sensitive or generated path cannot be delegated')
            confined_file(root, name)
        object.__setattr__(self, 'repo_root', root)
        object.__setattr__(self, 'worktree', root)
        object.__setattr__(self, 'allowed_files', allowed)
        object.__setattr__(self, 'protected_paths', protected)
        object.__setattr__(self, 'test_commands', tuple(self.test_commands))


class AgentStatus(str, Enum):
    QUEUED = 'queued'
    RUNNING = 'running'
    WAITING_INPUT = 'waiting_input'
    BLOCKED = 'blocked'
    QUOTA = 'quota'
    COMPLETE = 'complete'
    ERROR = 'error'
    UNKNOWN = 'unknown'
    CANCELLED = 'cancelled'


@dataclass(frozen=True)
class AgentEvent:
    status: AgentStatus
    sequence: int
    retry_after: float | None = None


@dataclass(frozen=True)
class AgentCapabilities:
    submit: bool = True
    status: bool = True
    continuation: bool = True
    cancel: bool = True
    live: bool = False
    provider: str = 'mock'
    version: str = ''
    events: bool = True
    artifacts: bool = True
    restart_status: bool = False
    resume: bool = False
    rate_limits: bool = False
    reason: str = ''


class CodingAgentAdapter(Protocol):
    def probe_capabilities(self) -> AgentCapabilities: ...
    def open_session(self, profile: ProjectProfile) -> str: ...
    def submit(self, session: str, prompt: str, idempotency_key: str, token: CancellationToken) -> None: ...
    def get_status(self, session: str) -> AgentEvent: ...
    def fetch_artifacts(self, session: str) -> tuple[str, ...]: ...
    def continue_session(self, session: str, prompt: str, idempotency_key: str, token: CancellationToken) -> None: ...
    def cancel(self, session: str) -> None: ...
