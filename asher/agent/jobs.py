"""Transactional job journal. Payloads, prompts, approvals and secrets stay out.

Recovery requires an exact plan supplied again by the authenticated caller.
The journal records hashes/typed outcomes, not executable serialized objects.
"""
from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import os
import re
import sqlite3
import threading
import time
from uuid import uuid4


JOB_SCHEMA = '''
CREATE TABLE IF NOT EXISTS schema_migrations(version INTEGER PRIMARY KEY);
CREATE TABLE IF NOT EXISTS jobs(
 job_id TEXT PRIMARY KEY, request_id TEXT NOT NULL, actor_id TEXT NOT NULL,
 plan_hash TEXT NOT NULL, status TEXT NOT NULL, dry_run INTEGER NOT NULL,
 created REAL NOT NULL, updated REAL NOT NULL, deadline REAL NOT NULL,
 max_attempts INTEGER NOT NULL, next_index INTEGER NOT NULL DEFAULT 0,
 runner TEXT NOT NULL, pid INTEGER NOT NULL, birth TEXT NOT NULL
);
CREATE UNIQUE INDEX IF NOT EXISTS jobs_one_runner ON jobs((1))
 WHERE status IN ('running','waiting_owner','paused','pause_requested');
CREATE TABLE IF NOT EXISTS job_steps(
 job_id TEXT NOT NULL REFERENCES jobs(job_id), ordinal INTEGER NOT NULL,
 step_id TEXT NOT NULL, tool TEXT NOT NULL, spec_hash TEXT NOT NULL,
 idempotent INTEGER NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
 attempts INTEGER NOT NULL DEFAULT 0, evidence_json TEXT NOT NULL DEFAULT '[]',
 PRIMARY KEY(job_id,ordinal), UNIQUE(job_id,step_id)
);
CREATE TABLE IF NOT EXISTS job_events(
 sequence INTEGER PRIMARY KEY AUTOINCREMENT,
 job_id TEXT NOT NULL REFERENCES jobs(job_id), ordinal INTEGER,
 status TEXT NOT NULL, observed REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS job_checkpoints(
 job_id TEXT PRIMARY KEY REFERENCES jobs(job_id), sequence INTEGER NOT NULL,
 next_index INTEGER NOT NULL, status TEXT NOT NULL
);
'''


class JobBlocked(RuntimeError):
    pass


@dataclass(frozen=True)
class JobBudget:
    max_steps: int = 32
    max_attempts: int = 64
    wall_seconds: float = 300

    def __post_init__(self):
        if not 1 <= self.max_steps <= 128 or not 1 <= self.max_attempts <= 256 or not 0 < self.wall_seconds <= 3600:
            raise ValueError('Invalid bounded job budget')


def digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, separators=(',', ':'), allow_nan=False).encode()).hexdigest()


def plan_hash(plan):
    return digest([{'id': s.step_id, 'call': s.call.call_id, 'tool': s.call.tool_name,
                    'arguments': s.call.arguments, 'depends_on': s.depends_on,
                    'postcondition': s.expected_postcondition, 'method': s.verification_method}
                   for s in plan.steps])


def spec_hash(definition):
    if definition is None:
        return digest(None)
    return digest([definition.name, definition.input_schema, definition.policy.capability,
                   int(definition.policy.risk), definition.idempotent,
                   definition.expected_postcondition, definition.verification_method])


def process_birth(pid):
    """PID reuse must not make an old journal look owned by a new process."""
    if os.name == 'nt':
        import ctypes
        from ctypes import wintypes as W
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.argtypes = (W.DWORD, W.BOOL, W.DWORD)
        kernel.OpenProcess.restype = W.HANDLE
        kernel.CloseHandle.argtypes = (W.HANDLE,)
        kernel.GetProcessTimes.argtypes = (W.HANDLE, *([ctypes.POINTER(W.FILETIME)] * 4))
        kernel.GetExitCodeProcess.argtypes = (W.HANDLE, ctypes.POINTER(W.DWORD))
        handle = kernel.OpenProcess(0x1000, False, pid)
        if not handle:
            # Only ERROR_INVALID_PARAMETER proves no such process. Access denied
            # remains conservatively alive, never permission to steal its work.
            return '' if ctypes.get_last_error() == 87 else '?'
        try:
            exit_code = W.DWORD()
            if not kernel.GetExitCodeProcess(handle, ctypes.byref(exit_code)):
                return '?'
            if exit_code.value != 259:  # STILL_ACTIVE; a dead process can retain open handles.
                return ''
            values = [W.FILETIME() for _ in range(4)]
            if not kernel.GetProcessTimes(handle, *(ctypes.byref(v) for v in values)):
                return '?'
            return str((values[0].dwHighDateTime << 32) | values[0].dwLowDateTime)
        finally:
            kernel.CloseHandle(handle)
    try:
        with open(f'/proc/{pid}/stat') as stream:
            return stream.read().rsplit(')', 1)[1].split()[19]
    except OSError:
        try:
            os.kill(pid, 0)
            return '?'
        except ProcessLookupError:
            return ''
        except PermissionError:
            return '?'


class JobStore:
    def __init__(self, database, *, clock=time.time, fault=None):
        self.database = database
        self.clock = clock
        self.fault = fault or (lambda *args: None)
        self.runner = uuid4().hex
        self.pid, self.birth = os.getpid(), process_birth(os.getpid())
        self._lock = threading.Lock()
        self._subscribers = []
        self.recover_abandoned()

    def subscribe(self, callback):
        with self._lock:
            self._subscribers.append(callback)
        def unsubscribe():
            with self._lock:
                if callback in self._subscribers:
                    self._subscribers.remove(callback)
        return unsubscribe

    def _publish(self, job_id):
        with self._lock:
            subscribers = tuple(self._subscribers)
        for callback in subscribers:
            try:
                callback(job_id)  # No payloads/user text in notifications.
            except Exception:
                pass

    def _event(self, connection, job_id, status, ordinal=None):
        now = self.clock()
        connection.execute('UPDATE jobs SET updated=? WHERE job_id=?', (now, job_id))
        sequence = connection.execute('INSERT INTO job_events(job_id,ordinal,status,observed) VALUES(?,?,?,?)',
                                      (job_id, ordinal, status, now)).lastrowid
        connection.execute('INSERT INTO job_checkpoints SELECT job_id,?,next_index,status FROM jobs WHERE job_id=? '
                           'ON CONFLICT(job_id) DO UPDATE SET sequence=excluded.sequence,next_index=excluded.next_index,status=excluded.status',
                           (sequence, job_id))

    def create(self, plan, session, registry, dry_run, budget):
        if len(plan.steps) > budget.max_steps:
            raise JobBlocked('Step budget exceeded before dispatch')
        now = self.clock()
        try:
            with self.database.transaction() as c:
                c.execute('INSERT INTO jobs VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)',
                    (plan.plan_id, plan.request_id, session.actor.user_id, plan_hash(plan), 'running', int(dry_run),
                     now, now, now + budget.wall_seconds, budget.max_attempts, 0, self.runner, self.pid, self.birth))
                for index, step in enumerate(plan.steps):
                    definition = registry.get(step.call.tool_name)
                    name = step.call.tool_name if re.fullmatch(r'[a-zA-Z0-9_.-]{1,80}', step.call.tool_name) else 'unknown'
                    c.execute('INSERT INTO job_steps(job_id,ordinal,step_id,tool,spec_hash,idempotent) VALUES(?,?,?,?,?,?)',
                              (plan.plan_id, index, step.step_id, name, spec_hash(definition), bool(definition and definition.idempotent)))
                self._event(c, plan.plan_id, 'created')
        except sqlite3.IntegrityError as error:
            raise JobBlocked('Job already exists or another execution owns this database') from error
        self._publish(plan.plan_id)
        self.fault('created', plan.plan_id, -1)

    def before_step(self, job_id, index):
        with self.database.transaction() as c:
            row = c.execute('SELECT * FROM jobs WHERE job_id=?', (job_id,)).fetchone()
            count = c.execute('SELECT SUM(attempts) FROM job_steps WHERE job_id=?', (job_id,)).fetchone()[0]
            if not row or row['runner'] != self.runner or row['status'] not in ('running', 'waiting_owner'):
                raise JobBlocked('Job is no longer owned by this execution')
            if row['deadline'] <= self.clock() or count >= row['max_attempts']:
                raise JobBlocked('Job deadline or attempt budget exhausted')
            c.execute("UPDATE job_steps SET status='dispatching',attempts=attempts+1 WHERE job_id=? AND ordinal=?", (job_id, index))
            c.execute("UPDATE jobs SET status='running' WHERE job_id=?", (job_id,))
            self._event(c, job_id, 'dispatching', index)
        self._publish(job_id)
        self.fault('dispatching', job_id, index)
        return max(0.001, row['deadline'] - self.clock())

    def acknowledge(self, job_id, index, result):
        status = result.outcome.value
        # Deliberately omit evidence data/summary, error messages, prompts and args.
        evidence = [{'id': digest(e.evidence_id), 'observed': e.observed_at.isoformat()}
                    for e in result.evidence[:32]]
        with self.database.transaction() as c:
            row = c.execute('SELECT * FROM jobs WHERE job_id=?', (job_id,)).fetchone()
            if row['runner'] != self.runner or row['status'] not in ('running', 'pause_requested'):
                raise JobBlocked('Late acknowledgement rejected')
            c.execute('UPDATE job_steps SET status=?,evidence_json=? WHERE job_id=? AND ordinal=?',
                      (status, json.dumps({'grade': result.verification.grade.value if result.verification else 'not_observed',
                                           'references': evidence}), job_id, index))
            next_index = index + 1 if result.success else index
            job_status = 'waiting_owner' if status == 'waiting_owner' else row['status']
            c.execute('UPDATE jobs SET next_index=?,status=? WHERE job_id=?', (next_index, job_status, job_id))
            self._event(c, job_id, status, index)
        self._publish(job_id)
        self.fault('acknowledged', job_id, index)

    def set_status(self, job_id, status):
        with self.database.transaction() as c:
            row = c.execute('SELECT * FROM jobs WHERE job_id=?', (job_id,)).fetchone()
            if not row or row['runner'] != self.runner or row['status'] in ('cancelled', 'failed', 'verified', 'dry_run', 'dispatched_unverified'):
                return
            c.execute('UPDATE jobs SET status=? WHERE job_id=?', (status, job_id))
            self._event(c, job_id, status)
        self._publish(job_id)

    def recover_abandoned(self):
        with self.database.transaction() as c:
            rows = c.execute("SELECT * FROM jobs WHERE status IN ('running','waiting_owner','paused','pause_requested')").fetchall()
            for row in rows:
                birth = process_birth(row['pid'])
                if birth == '?' or (birth and birth == row['birth']):
                    continue
                uncertain = c.execute("SELECT 1 FROM job_steps WHERE job_id=? AND status IN ('dispatching','paused','failed','cancelled') AND idempotent=0",
                                      (row['job_id'],)).fetchone()
                state = 'unknown_reconcile' if uncertain else 'ready_to_resume'
                c.execute('UPDATE jobs SET status=? WHERE job_id=?', (state, row['job_id']))
                self._event(c, row['job_id'], state)

    def claim(self, job_id, plan, session, registry):
        with self.database.transaction() as c:
            row = c.execute('SELECT * FROM jobs WHERE job_id=?', (job_id,)).fetchone()
            if not row or row['actor_id'] != session.actor.user_id or row['plan_hash'] != plan_hash(plan):
                raise JobBlocked('Recovery requires the original actor and exact original plan')
            if row['status'] != 'ready_to_resume':
                raise JobBlocked('This task requires external reconciliation; replay is blocked')
            steps = c.execute('SELECT * FROM job_steps WHERE job_id=? ORDER BY ordinal', (job_id,)).fetchall()
            for saved, step in zip(steps, plan.steps):
                if saved['spec_hash'] != spec_hash(registry.get(step.call.tool_name)):
                    raise JobBlocked('Tool contract changed; review required')
                if saved['status'] in ('dispatching', 'paused', 'failed', 'cancelled') and (not saved['idempotent'] or step.call.tool_name.startswith('web.')):
                    raise JobBlocked('Uncertain operation requires external reconciliation')
            if self.clock() >= row['deadline']:
                raise JobBlocked('Original job deadline expired')
            try:
                c.execute("UPDATE jobs SET status='running',runner=?,pid=?,birth=? WHERE job_id=?", (self.runner, self.pid, self.birth, job_id))
            except sqlite3.IntegrityError as error:
                raise JobBlocked('Another execution is active') from error
            self._event(c, job_id, 'resumed')
        self._publish(job_id)
        return dict(row), [dict(s) for s in steps]

    def list_jobs(self, actor_id, limit=100):
        with self.database.connect() as c:
            rows = c.execute('SELECT job_id,request_id,status,dry_run,created,updated,next_index,deadline FROM jobs '
                             'WHERE actor_id=? ORDER BY created DESC LIMIT ?', (actor_id, max(1, min(100, limit)))).fetchall()
            return tuple({**dict(row), 'steps': tuple(dict(s) for s in c.execute(
                'SELECT ordinal,tool,status,attempts FROM job_steps WHERE job_id=? ORDER BY ordinal', (row['job_id'],)))} for row in rows)

    def request_id(self, job_id, actor_id):
        with self.database.connect() as c:
            row = c.execute('SELECT request_id FROM jobs WHERE job_id=? AND actor_id=?', (job_id, actor_id)).fetchone()
        if not row:
            raise JobBlocked('Task is unavailable to this actor')
        return row['request_id']

    def cancel_saved(self, job_id, actor_id):
        with self.database.transaction() as c:
            row = c.execute('SELECT * FROM jobs WHERE job_id=? AND actor_id=?', (job_id, actor_id)).fetchone()
            if not row or row['status'] not in ('ready_to_resume', 'unknown_reconcile'):
                raise JobBlocked('Task is not an abandoned task owned by this actor')
            c.execute("UPDATE jobs SET status='cancelled' WHERE job_id=?", (job_id,))
            self._event(c, job_id, 'cancelled')
        self._publish(job_id)
