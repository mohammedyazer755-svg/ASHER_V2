"""Bounded in-process conversation/task memory."""

from __future__ import annotations

import threading
from collections import OrderedDict, deque
from asher.core.redaction import redact_text
from asher.memory.store import project_scope
from dataclasses import dataclass, field
from datetime import datetime

from asher.types import utc_now


@dataclass(frozen=True)
class ConversationTurn:
    role: str
    text: str
    timestamp: datetime = field(default_factory=utc_now)


class WorkingMemory:
    def __init__(self, maximum_turns: int = 20) -> None:
        self.maximum_turns = maximum_turns
        self._turns = OrderedDict()
        self._lock = threading.Lock()

    def append(self, session_id: str, role: str, text: str, *, project_id: str = '') -> ConversationTurn:
        key = (session_id, project_scope(project_id))
        turn = ConversationTurn(role=role, text=redact_text(text)[:4000], timestamp=utc_now())
        with self._lock:
            if key not in self._turns:
                if len(self._turns) >= 128:
                    self._turns.popitem(last=False)
                self._turns[key] = deque(maxlen=self.maximum_turns)
            self._turns.move_to_end(key)
            self._turns[key].append(turn)
        return turn

    def recent(self, session_id: str, limit: int = 8, *, project_id: str = '') -> list[ConversationTurn]:
        with self._lock:
            return list(self._turns.get((session_id, project_scope(project_id)), ())) [-max(1, min(limit, self.maximum_turns)):]

    def clear(self, session_id: str) -> None:
        with self._lock:
            for key in [key for key in self._turns if key[0] == session_id]:
                self._turns.pop(key, None)
