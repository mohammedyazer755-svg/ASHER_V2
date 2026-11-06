"""Consent-aware, editable SQLite long-term memory."""

from __future__ import annotations

import json
import math
import re
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from uuid import uuid4

from asher.core.redaction import contains_prohibited_secret, redact_text
from asher.storage import Database
from asher.types import Actor, Role


MEMORY_TYPES = {
    "episodic",
    "interaction_preference",
    "people_relationship",
    "preference_routine",
    "project_goal",
    "semantic",
    "task",
}
SOURCE_TYPES = {'user', 'correction', 'task_handoff', 'verified_outcome', 'legacy'}
MAX_RECORDS = 1000
MAX_OWNER_BYTES = 4 * 1024 * 1024


def project_scope(value: str) -> str:
    if not isinstance(value, str) or (value and not re.fullmatch(r'[A-Za-z0-9_-]{1,64}', value)):
        raise ValueError('Project ID must be a plain 1–64 character identifier')
    return value.casefold()


def aware_time(value, field):
    if value is not None and (not isinstance(value, datetime) or value.tzinfo is None or value.utcoffset() is None):
        raise ValueError(field + ' must include a timezone')
    return value.astimezone(UTC) if value is not None else None


@dataclass(frozen=True)
class MemoryRecord:
    memory_id: str
    owner_id: str
    memory_type: str
    key: str
    value: str
    source: str
    confidence: float
    sensitivity: str
    consented: bool
    created_at: datetime
    updated_at: datetime
    expires_at: datetime | None = None
    project_id: str = ''
    owner_session_id: str = ''
    source_type: str = 'legacy'
    source_id: str = ''
    review_at: datetime | None = None
    annotations: tuple[str, ...] = ()

    def to_dict(self) -> dict[str, Any]:
        value = asdict(self)
        for field in ("created_at", "updated_at", "expires_at", 'review_at'):
            if value[field] is not None:
                value[field] = value[field].isoformat()
        return value


def _parse_time(value: str | None) -> datetime | None:
    return datetime.fromisoformat(value) if value else None


def _canonical_key(value: str) -> str:
    return re.sub(r"\s+", " ", value.strip()).casefold()


def _credential_field(value: str) -> bool:
    normalized = re.sub(r"[^a-z0-9]+", "_", value.casefold()).strip("_")
    return normalized in {
        "password",
        "passcode",
        "pin",
        "api_key",
        "api_token",
        "access_token",
        "refresh_token",
        "secret",
        "secret_token",
        "credential",
        "credentials",
    }


class MemoryStore:
    def __init__(self, database: Database, *, clock=None) -> None:
        self.database = database
        self.clock = clock or (lambda: datetime.now(UTC))

    def _setting(self, key: str, default: str) -> str:
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT setting_value FROM app_settings WHERE setting_key=?",
                (key,),
            ).fetchone()
        return default if row is None else str(row["setting_value"])

    @property
    def enabled(self) -> bool:
        return self._setting("memory_enabled", "true").casefold() == "true"

    @property
    def retention_days(self) -> int:
        try:
            value = int(self._setting("memory_retention_days", "0"))
        except ValueError:
            return 0
        return value if 0 <= value <= 3650 else 0

    def configure(self, *, enabled: bool, retention_days: int) -> None:
        if isinstance(retention_days, bool) or not 0 <= int(retention_days) <= 3650:
            raise ValueError("memory retention must be between 0 and 3650 days")
        now = datetime.now(UTC).isoformat()
        values = {
            "memory_enabled": "true" if bool(enabled) else "false",
            "memory_retention_days": str(int(retention_days)),
        }
        with self.database.transaction() as connection:
            for key, value in values.items():
                connection.execute(
                    "INSERT INTO app_settings(setting_key, setting_value, updated_at) "
                    "VALUES(?, ?, ?) ON CONFLICT(setting_key) DO UPDATE SET "
                    "setting_value=excluded.setting_value, updated_at=excluded.updated_at",
                    (key, value, now),
                )

    def _require_enabled(self) -> None:
        if not self.enabled:
            raise PermissionError(
                "Long-term memory is disabled in local privacy settings"
            )

    def _retained_until(self, supplied: datetime | None) -> datetime | None:
        supplied = aware_time(supplied, 'Expiry')
        days = self.retention_days
        ceiling = self.clock() + timedelta(days=days) if days else None
        result = min(supplied, ceiling) if supplied is not None and ceiling else supplied or ceiling
        if result is not None and result <= self.clock():
            raise ValueError('Expiry must be in the future')
        return result

    @staticmethod
    def _scope_access(requester, owner_id, project_id):
        return not project_id or (requester.role is Role.OWNER and requester.user_id == owner_id)

    @staticmethod
    def _validate_content(key, value, source, source_id, session_id, source_type):
        for text, maximum in ((key, 200), (value, 4000), (source, 300), (source_id, 128), (session_id, 128)):
            if not isinstance(text, str) or len(text) > maximum or contains_prohibited_secret(text) or _credential_field(text):
                raise ValueError('Memory text/metadata is too long or credential-like')
        if source_type not in SOURCE_TYPES:
            raise ValueError('Unsupported memory source type')

    @staticmethod
    def _check_budget(connection, owner_id, key, value, source, source_id, replacing=None):
        rows = connection.execute('SELECT memory_id,memory_key,value,source,source_id FROM memory_records WHERE owner_id=?', (owner_id,)).fetchall()
        others = [row for row in rows if row['memory_id'] != replacing]
        size = sum(len(str(row[k]).encode('utf-8')) for row in others for k in ('memory_key', 'value', 'source', 'source_id'))
        size += sum(len(item.encode('utf-8')) for item in (key, value, source, source_id))
        if len(others) >= MAX_RECORDS or size > MAX_OWNER_BYTES:
            raise ValueError('Memory storage budget reached; review/delete or purge expired records first')

    @staticmethod
    def _can_access(requester: Actor, owner_id: str, capability: str) -> bool:
        if requester.role is Role.OWNER and requester.user_id == owner_id:
            return True
        if requester.role is not Role.TRUSTED:
            return False
        if capability in requester.permissions:
            return True
        aliases = {
            "memory.read": {"private_memory", "memory.read"},
            "memory.write": {"private_memory_write", "memory.write"},
        }
        allowed = aliases.get(capability, {capability})
        return any(perm in requester.permissions for perm in allowed)

    def _from_row(self, row: Any) -> MemoryRecord:
        review_at = _parse_time(row['review_at'])
        return MemoryRecord(
            memory_id=row["memory_id"],
            owner_id=row["owner_id"],
            memory_type=row["memory_type"],
            key=row["memory_key"],
            value=row["value"],
            source=redact_text(row["source"]),
            confidence=float(row["confidence"]),
            sensitivity=row["sensitivity"],
            consented=bool(row["consented"]),
            created_at=datetime.fromisoformat(row["created_at"]),
            updated_at=datetime.fromisoformat(row["updated_at"]),
            expires_at=_parse_time(row["expires_at"]),
            project_id=row['project_id'], owner_session_id=row['owner_session_id'],
            source_type=row['source_type'], source_id=row['source_id'], review_at=review_at,
            annotations=tuple(name for name, active in (
                ('uncertain', float(row['confidence']) < .8),
                ('legacy_provenance', row['source_type'] == 'legacy'),
                ('review_due', review_at is not None and review_at <= self.clock())) if active),
        )

    def put(
        self,
        requester: Actor,
        *,
        owner_id: str,
        memory_type: str,
        key: str,
        value: str,
        source: str,
        confidence: float = 1.0,
        sensitivity: str = "normal",
        consented: bool = False,
        confirmed: bool = False,
        expires_at: datetime | None = None,
        project_id: str = '',
        owner_session_id: str = '',
        source_type: str = 'user',
        source_id: str = '',
        review_at: datetime | None = None,
    ) -> MemoryRecord:
        self._require_enabled()
        project_id = project_scope(project_id)
        if not self._scope_access(requester, owner_id, project_id):
            raise PermissionError('Project memory requires its authenticated owner')
        if project_id and not owner_session_id:
            raise PermissionError('Project memory requires owner session provenance')
        if not self._can_access(requester, owner_id, "memory.write"):
            raise PermissionError("Private memory access denied")
        if not confirmed:
            raise PermissionError("Memory creation and updates require explicit confirmation")
        if memory_type not in MEMORY_TYPES:
            raise ValueError(f"Unsupported memory type: {memory_type}")
        key = _canonical_key(key)
        value = value.strip()
        source = source.strip() or "user"
        self._validate_content(key, value, source, source_id, owner_session_id, source_type)
        review_at = aware_time(review_at, 'Review date')
        if not key or not value:
            raise ValueError("Memory key and value are required")
        if isinstance(confidence, bool) or not math.isfinite(float(confidence)) or not 0.0 <= float(confidence) <= 1.0:
            raise ValueError("Confidence must be between 0 and 1")
        if sensitivity not in {"normal", "sensitive"}:
            raise ValueError("Sensitivity must be normal or sensitive")
        if sensitivity == "sensitive" and not consented:
            raise PermissionError("Sensitive memory requires explicit consent")
        if _credential_field(key) or _credential_field(value) or contains_prohibited_secret(value) or contains_prohibited_secret(key):
            raise ValueError("Passwords, PINs, API keys, tokens, and credentials cannot be stored")

        now = self.clock()
        expires_at = self._retained_until(expires_at)
        memory_id = uuid4().hex
        with self.database.transaction() as connection:
            existing = connection.execute(
                "SELECT memory_id, created_at FROM memory_records "
                "WHERE owner_id=? AND project_id=? AND memory_type=? AND memory_key=?",
                (owner_id, project_id, memory_type, key),
            ).fetchone()
            self._check_budget(connection, owner_id, key, value, source, source_id, existing['memory_id'] if existing else None)
            if existing:
                memory_id = existing["memory_id"]
                created_at = existing["created_at"]
                connection.execute(
                    "UPDATE memory_records SET value=?, source=?, confidence=?, sensitivity=?, "
                    "consented=?, updated_at=?, expires_at=?, deleted_at=NULL WHERE memory_id=?",
                    (
                        value,
                        source,
                        confidence,
                        sensitivity,
                        int(consented),
                        now.isoformat(),
                        expires_at.isoformat() if expires_at else None,
                        memory_id,
                    ),
                )
            else:
                created_at = now.isoformat()
                connection.execute(
                    "INSERT INTO memory_records(memory_id, owner_id, project_id, memory_type, memory_key, value, "
                    "source, confidence, sensitivity, consented, created_at, updated_at, expires_at) "
                    "VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                    (
                        memory_id,
                        owner_id,
                        project_id,
                        memory_type,
                        key,
                        value,
                        source,
                        confidence,
                        sensitivity,
                        int(consented),
                        created_at,
                        now.isoformat(),
                        expires_at.isoformat() if expires_at else None,
                    ),
                )
            connection.execute('UPDATE memory_records SET project_id=?,owner_session_id=?,source_type=?,source_id=?,review_at=? WHERE memory_id=?',
                (project_id, owner_session_id, source_type, source_id, review_at.isoformat() if review_at else None, memory_id))
        record = self.get(requester, memory_id, project_id=project_id)
        assert record is not None
        return record

    def update(
        self,
        requester: Actor,
        memory_id: str,
        *,
        memory_type: str,
        value: str,
        source: str,
        confidence: float = 1.0,
        sensitivity: str = "normal",
        consented: bool = False,
        confirmed: bool = False,
        expires_at: datetime | None = None,
        project_id: str = '',
        owner_session_id: str = '',
        review_at: datetime | None = None,
    ) -> MemoryRecord:
        """Update one record atomically while preserving its stable ID.

        The UI and tool layer use this method instead of delete-then-create,
        which avoids a transient missing-memory window and preserves audit and
        references held by callers.
        """

        self._require_enabled()
        project_id = project_scope(project_id)
        current = self.get(requester, memory_id, project_id=project_id)
        if current is None:
            raise KeyError("Memory was not found")
        if review_at is None:
            review_at = current.review_at
        if expires_at is None:
            expires_at = current.expires_at
        if not self._can_access(requester, current.owner_id, "memory.write"):
            raise PermissionError("Private memory access denied")
        if not confirmed:
            raise PermissionError("Memory updates require explicit confirmation")
        if memory_type not in MEMORY_TYPES:
            raise ValueError(f"Unsupported memory type: {memory_type}")
        value = value.strip()
        source = source.strip() or "user"
        self._validate_content(current.key, value, source, current.source_id, owner_session_id, 'correction')
        if project_id and not owner_session_id:
            raise PermissionError('Project correction requires owner session provenance')
        review_at = aware_time(review_at, 'Review date')
        if not value:
            raise ValueError("Memory value is required")
        if isinstance(confidence, bool) or not math.isfinite(float(confidence)) or not 0.0 <= float(confidence) <= 1.0:
            raise ValueError("Confidence must be between 0 and 1")
        if sensitivity not in {"normal", "sensitive"}:
            raise ValueError("Sensitivity must be normal or sensitive")
        if sensitivity == "sensitive" and not consented:
            raise PermissionError("Sensitive memory requires explicit consent")
        if _credential_field(value) or contains_prohibited_secret(value):
            raise ValueError("Passwords, PINs, API keys, tokens, and credentials cannot be stored")

        now = self.clock()
        expires_at = self._retained_until(expires_at)
        try:
            with self.database.transaction() as connection:
                duplicate = connection.execute(
                    "SELECT memory_id FROM memory_records "
                    "WHERE owner_id=? AND project_id=? AND memory_type=? AND memory_key=? "
                    "AND memory_id<>? AND deleted_at IS NULL",
                    (current.owner_id, project_id, memory_type, current.key, memory_id),
                ).fetchone()
                if duplicate:
                    raise ValueError("A memory with that type and key already exists")
                self._check_budget(connection, current.owner_id, current.key, value, source, current.source_id, memory_id)
                connection.execute(
                    "UPDATE memory_records SET memory_type=?, value=?, source=?, confidence=?, "
                    "sensitivity=?, consented=?, updated_at=?, expires_at=? WHERE memory_id=?",
                    (
                        memory_type,
                        value,
                        source,
                        confidence,
                        sensitivity,
                        int(consented),
                        now.isoformat(),
                        expires_at.isoformat() if expires_at else None,
                        memory_id,
                    ),
                )
                connection.execute('UPDATE memory_records SET owner_session_id=?,source_type=?,review_at=? WHERE memory_id=?',
                    (owner_session_id, 'correction', review_at.isoformat() if review_at else None, memory_id))
        except Exception:
            raise
        record = self.get(requester, memory_id, project_id=project_id)
        if record is None:
            raise RuntimeError("Memory update could not be verified")
        return record

    def get(self, requester: Actor, memory_id: str, *, project_id: str = '', include_expired=False) -> MemoryRecord | None:
        project_id = project_scope(project_id)
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT * FROM memory_records WHERE memory_id=? AND project_id=? AND deleted_at IS NULL",
                (memory_id, project_id),
            ).fetchone()
        if row is None or not self._can_access(requester, row["owner_id"], "memory.read") or not self._scope_access(requester, row['owner_id'], project_id):
            return None
        record = self._from_row(row)
        if record.expires_at and record.expires_at <= self.clock():
            if not include_expired or requester.role is not Role.OWNER or requester.user_id != record.owner_id:
                return None
        return record

    def list(
        self,
        requester: Actor,
        *,
        owner_id: str,
        memory_type: str | None = None,
        query: str = "",
        include_sensitive: bool = True,
        limit: int = 200,
        project_id: str = '',
        include_global: bool = False,
    ) -> list[MemoryRecord]:
        project_id = project_scope(project_id)
        if include_global and (requester.role is not Role.OWNER or requester.user_id != owner_id):
            raise PermissionError('Only the owner may explicitly recall across global/project scope')
        if not self._can_access(requester, owner_id, "memory.read") or not self._scope_access(requester, owner_id, project_id):
            return []
        clauses = ["owner_id=?", "deleted_at IS NULL", "(expires_at IS NULL OR expires_at>?)"]
        parameters: list[Any] = [owner_id, self.clock().isoformat()]
        clauses.append('(project_id=? OR project_id=\'\')' if include_global else 'project_id=?')
        parameters.append(project_id)
        if memory_type:
            clauses.append("memory_type=?")
            parameters.append(memory_type)
        if query.strip():
            clauses.append("(memory_key LIKE ? ESCAPE '\\' OR value LIKE ? ESCAPE '\\')")
            escaped = query.strip().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
            parameters.extend([f"%{escaped}%", f"%{escaped}%"])
        if not include_sensitive:
            clauses.append("sensitivity='normal'")
        parameters.append(max(1, min(limit, 1000)))
        sql = "SELECT * FROM memory_records WHERE " + " AND ".join(clauses) + " ORDER BY updated_at DESC LIMIT ?"
        with self.database.connect() as connection:
            rows = connection.execute(sql, parameters).fetchall()
        return [self._from_row(row) for row in rows]

    def delete(self, requester: Actor, memory_id: str, *, confirmed: bool = False, project_id: str = '') -> bool:
        """Permanently remove one record after an explicit confirmation.

        A prior implementation only set ``deleted_at``.  That made a user
        deletion reversible by anyone with filesystem access to SQLite and
        left the plaintext in the main database/WAL indefinitely.  Explicit
        deletion now removes the row; callers that need expiry bookkeeping can
        still use :meth:`purge_expired` followed by :meth:`purge_deleted`.
        """

        record = self.get(requester, memory_id, project_id=project_id, include_expired=True)
        if record is None:
            return False
        if not self._can_access(requester, record.owner_id, "memory.write"):
            raise PermissionError("Private memory access denied")
        if not confirmed:
            raise PermissionError("Memory deletion requires explicit confirmation")
        with self.database.transaction() as connection:
            result = connection.execute(
                "DELETE FROM memory_records WHERE memory_id=? AND deleted_at IS NULL",
                (memory_id,),
            )
        self._compact_after_delete()
        return result.rowcount == 1

    def purge_expired(self, requester: Actor, *, owner_id: str, project_id: str = '') -> int:
        project_id = project_scope(project_id)
        if not self._scope_access(requester, owner_id, project_id):
            raise PermissionError('Project memory requires its authenticated owner')
        if not self._can_access(requester, owner_id, "memory.write"):
            raise PermissionError("Private memory access denied")
        now = self.clock().isoformat()
        with self.database.transaction() as connection:
            result = connection.execute(
                "DELETE FROM memory_records "
                "WHERE owner_id=? AND project_id=? AND deleted_at IS NULL AND expires_at IS NOT NULL AND expires_at<=?",
                (owner_id, project_id, now),
            )
        if result.rowcount:
            self._compact_after_delete()
        return result.rowcount

    def purge_deleted(self, requester: Actor, *, owner_id: str, project_id: str = '') -> int:
        project_id = project_scope(project_id)
        if not self._scope_access(requester, owner_id, project_id):
            raise PermissionError('Project memory requires its authenticated owner')
        """Permanently remove expired/tombstoned records for one owner."""

        if not self._can_access(requester, owner_id, "memory.write"):
            raise PermissionError("Private memory access denied")
        with self.database.transaction() as connection:
            result = connection.execute(
                "DELETE FROM memory_records WHERE owner_id=? AND project_id=? AND deleted_at IS NOT NULL",
                (owner_id, project_id),
            )
        self._compact_after_delete()
        return result.rowcount

    def _compact_after_delete(self) -> None:
        """Checkpoint SQLite's WAL so deleted plaintext is not retained there."""

        try:
            with self.database.connect() as connection:
                connection.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except Exception:
            # The row deletion is authoritative even if another process keeps
            # the WAL busy.  A later maintenance pass can checkpoint it.
            pass

    def export_json(self, requester: Actor, *, owner_id: str, destination: str | Path, project_id: str = '') -> Path:
        if requester.role is not Role.OWNER or requester.user_id != owner_id:
            raise PermissionError("Only the owner can export private memory")
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        records = [item.to_dict() for item in self.list(requester, owner_id=owner_id, limit=1000, project_id=project_id)]
        temporary = destination.with_suffix(destination.suffix + ".tmp")
        temporary.write_text(json.dumps({"memories": records}, indent=2, ensure_ascii=False), encoding="utf-8")
        temporary.replace(destination)
        return destination
