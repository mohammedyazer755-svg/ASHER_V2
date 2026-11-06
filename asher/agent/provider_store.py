"""Metadata-only submission ledger; a committed intent is never blindly replayed."""
import json
import math
import sqlite3
import time
import uuid

from asher.agent.project_store import fingerprint, profile_hash


PROVIDER_SCHEMA = '''
CREATE TABLE IF NOT EXISTS coding_sessions(
 session_id TEXT PRIMARY KEY, provider TEXT NOT NULL, version TEXT NOT NULL,
 profile_hash TEXT NOT NULL, created REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS coding_attempts(
 idempotency_key TEXT PRIMARY KEY,
 session_id TEXT NOT NULL REFERENCES coding_sessions(session_id),
 prompt_hash TEXT NOT NULL, status TEXT NOT NULL,
 provider_session TEXT NOT NULL DEFAULT '', retry_at REAL,
 sequence INTEGER NOT NULL DEFAULT 0, updated REAL NOT NULL,
 evidence_json TEXT NOT NULL DEFAULT '{}'
);
CREATE INDEX IF NOT EXISTS coding_attempts_session ON coding_attempts(session_id, updated);
'''


class ProviderStore:
    def __init__(self, database, clock=time.time):
        self.database, self.clock = database, clock

    def open(self, provider, version, profile):
        session = uuid.uuid4().hex
        with self.database.transaction() as c:
            c.execute('INSERT INTO coding_sessions VALUES(?,?,?,?,?)',
                      (session, provider, version, profile_hash(profile), self.clock()))
        return session

    def begin(self, session, key, prompt):
        """Reserve before Popen. Conflicting reuse fails, matching reuse never sends."""
        with self.database.transaction() as c:
            row = c.execute('SELECT * FROM coding_attempts WHERE idempotency_key=?', (key,)).fetchone()
            if row:
                if row['session_id'] != session or row['prompt_hash'] != fingerprint(prompt):
                    raise ValueError('Submission key conflicts with saved work')
                return False
            c.execute('INSERT INTO coding_attempts(idempotency_key,session_id,prompt_hash,status,updated) VALUES(?,?,?,?,?)',
                      (key, session, fingerprint(prompt), 'submission_intent', self.clock()))
        return True

    def update(self, key, status, *, provider_session=None, retry_after=None, evidence=None):
        if retry_after is not None and (not math.isfinite(retry_after) or not 0 <= retry_after <= 86400):
            raise ValueError('Invalid retry delay')
        with self.database.transaction() as c:
            c.execute('UPDATE coding_attempts SET status=?, sequence=sequence+1, updated=?, evidence_json=? WHERE idempotency_key=?',
                      (status, self.clock(), json.dumps(evidence or {}, sort_keys=True), key))
            if provider_session is not None:
                # Store only UUID session identities, never arbitrary provider text.
                value = str(uuid.UUID(provider_session))
                c.execute('UPDATE coding_attempts SET provider_session=? WHERE idempotency_key=?', (value, key))
            if retry_after is not None:
                c.execute('UPDATE coding_attempts SET retry_at=? WHERE idempotency_key=?', (self.clock() + retry_after, key))

    def latest(self, session):
        with self.database.connect() as c:
            row = c.execute('SELECT * FROM coding_attempts WHERE session_id=? ORDER BY updated DESC, rowid DESC LIMIT 1', (session,)).fetchone()
            return dict(row) if row else None

    def cooldown(self, session):
        row = self.latest(session)
        return max(0, (row['retry_at'] or 0) - self.clock()) if row else 0
