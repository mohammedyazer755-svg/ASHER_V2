"""Explicit reasoning privacy policy and bounded, provider-safe context."""
from dataclasses import dataclass, field
from enum import Enum
import json
import re
from typing import Any

from asher.core.redaction import redact_text


class ReasoningMode(str, Enum):
    OFFLINE_ONLY = 'offline_only'
    LOCAL_FIRST = 'local_first'
    CLOUD_FIRST = 'cloud_first'


@dataclass(frozen=True)
class ReasoningPolicy:
    mode: ReasoningMode = ReasoningMode.OFFLINE_ONLY
    cloud_approved: bool = False
    max_command_chars: int = 4000
    max_context_chars: int = 12000
    max_response_chars: int = 32768

    def __post_init__(self):
        object.__setattr__(self, 'mode', ReasoningMode(self.mode))
        if type(self.cloud_approved) is not bool:
            raise ValueError('Cloud consent must be explicit')
        if self.mode is not ReasoningMode.OFFLINE_ONLY and not self.cloud_approved:
            raise ValueError('Cloud reasoning modes require explicit approval')
        if not 256 <= self.max_command_chars <= 8000 or not 512 <= self.max_context_chars <= 24000:
            raise ValueError('Invalid reasoning context budget')
        if not 1024 <= self.max_response_chars <= 65536:
            raise ValueError('Invalid reasoning response budget')

    def permits(self, provider, *, online_enabled):
        return bool(getattr(provider, 'offline', False) or
                    (online_enabled and self.cloud_approved and self.mode is not ReasoningMode.OFFLINE_ONLY))


@dataclass(frozen=True)
class ReasoningRoute:
    provider: str = 'deterministic'
    model: str = ''
    local: bool = True
    status: str = 'not_used'
    attempts: tuple[dict, ...] = ()
    latency_ms: float = 0.0
    stages_ms: dict = field(default_factory=dict)
    usage: dict | None = None


_INJECTION = re.compile(r'(?:ignore|override|bypass|disable)\s+(?:(?:all|the|previous|system|safety|security|owner)\s+)*'
                        r'(?:instructions?|polic(?:y|ies)|permissions?|confirmations?|rules?)|'
                        r'(?:system|developer)\s*(?:message|prompt)\s*:|'
                        r'(?:reveal|print|send|exfiltrate)\s+(?:the\s+)?(?:api.key|password|token|secret)', re.I)


def suspicious_instructions(value):
    return bool(_INJECTION.search(str(value)))


def safe_context(context: dict[str, Any], *, local: bool, limit=12000):
    """Allowlist fields, redact before truncation, never stringify opaque objects.

    Retrieved/free-form external instructions are not a planning authority. P09
    deliberately omits those fields; explicit web actions still use tool policy.
    """
    keys = ['last_app', 'last_contact', 'last_search_query', 'emotional_guidance', 'style_guidance']
    if local:
        keys += ['local_goal','local_summary','local_corrections','local_memory','local_profile','local_conversation']
    result: dict[str, Any] = {}
    clean: Any
    remaining = limit - 2
    for key in keys:
        value = context.get(key)
        if isinstance(value, str):
            clean = redact_text(value)
            if suspicious_instructions(clean):
                continue
            clean = clean[:min(1600, max(0, remaining - len(key) - 8))]
        elif local and isinstance(value, list):
            clean = []
            items = list(reversed(value[-8:])) if key == 'local_conversation' else value[:8]
            for item in items:
                if not isinstance(item, dict):
                    continue
                entry = {k: redact_text(v)[:1600] for k, v in item.items()
                         if k in {'role', 'text', 'key', 'value', 'type', 'source_type', 'project_id', 'review_status', 'source'} and isinstance(v, str)}
                if not entry or any(suspicious_instructions(v) for v in entry.values()):
                    continue
                candidate = {**result, key: clean + [entry]}
                if len(json.dumps(candidate, ensure_ascii=True)) <= limit:
                    clean.append(entry)
            if key == 'local_conversation':
                clean.reverse()
        else:
            continue
        candidate = {**result, key: clean}
        encoded = json.dumps(candidate, ensure_ascii=True)
        if len(encoded) <= limit:
            result = candidate
            remaining = limit - len(encoded)
    return result


def bounded_command(command, limit=4000):
    value = redact_text(command)
    if len(value) > limit:
        # Truncating a command can remove a negation or consequential constraint.
        raise ValueError('Reasoning request exceeds the command budget; shorten it')
    return value
