"""Minimal-context local retrieval without transmitting the full memory store."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass
from datetime import UTC, datetime

from asher.memory.store import MemoryRecord, MemoryStore
from asher.types import Actor


TOKEN_RE = re.compile(r"[a-z0-9']+")


@dataclass(frozen=True)
class RetrievedMemory:
    record: MemoryRecord
    score: float


def _tokens(text: str) -> set[str]:
    return set(TOKEN_RE.findall(text.casefold()))


class MemoryRetriever:
    def __init__(self, store: MemoryStore) -> None:
        self.store = store
        from asher.memory.semantic import SemanticIndex
        self.semantic = SemanticIndex(store)

    def retrieve(
        self,
        requester: Actor,
        *,
        owner_id: str,
        query: str,
        limit: int = 5,
        include_sensitive: bool = False,
        project_id: str = '',
        include_global: bool = False,
        semantic: bool = True,
    ) -> list[RetrievedMemory]:
        if not self.store.enabled:
            return []
        query_tokens = _tokens(query)
        if not query_tokens:
            return []
        candidates = self.store.list(
            requester,
            owner_id=owner_id,
            include_sensitive=include_sensitive,
            limit=1000,
            project_id=project_id, include_global=include_global,
        )
        now = self.store.clock()
        semantic_scores = self.semantic.scores(requester,query,candidates,project_id) if semantic else {}
        scored: list[RetrievedMemory] = []
        for record in candidates:
            record_tokens = _tokens(f"{record.key} {record.value} {record.memory_type}")
            overlap = len(query_tokens & record_tokens) / max(1, len(query_tokens | record_tokens))
            age_days = max(0.0, (now - record.updated_at).total_seconds() / 86400)
            recency = math.exp(-age_days / 180.0)
            score = 0.75 * overlap + 0.15 * recency + 0.10 * record.confidence
            if record.memory_id in semantic_scores:
                score=max(score,0.75*semantic_scores[record.memory_id]+0.15*recency+0.10*record.confidence)
            if overlap > 0 or record.memory_id in semantic_scores:
                scored.append(RetrievedMemory(record, score))
        scored.sort(key=lambda item: item.score, reverse=True)
        return scored[: max(1, min(limit, 10))]
