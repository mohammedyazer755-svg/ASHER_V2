"""Transactional, metadata-only supervisor evidence in the existing database."""
from dataclasses import asdict
import hashlib
import json
import sqlite3
import time


PROJECT_SCHEMA = '''
CREATE TABLE IF NOT EXISTS project_runs(
 run_id TEXT PRIMARY KEY, job_id TEXT NOT NULL, actor_id TEXT NOT NULL,
 profile_id TEXT NOT NULL, profile_hash TEXT NOT NULL, baseline TEXT NOT NULL,
 prompt_hash TEXT NOT NULL, session_id TEXT NOT NULL DEFAULT '',
 status TEXT NOT NULL, attempt INTEGER NOT NULL DEFAULT 0,
 report_json TEXT NOT NULL DEFAULT '{}', updated REAL NOT NULL
);
CREATE TABLE IF NOT EXISTS project_events(
 sequence INTEGER PRIMARY KEY AUTOINCREMENT,
 run_id TEXT NOT NULL REFERENCES project_runs(run_id), status TEXT NOT NULL,
 attempt INTEGER NOT NULL, observed REAL NOT NULL, evidence_json TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS project_runs_actor ON project_runs(actor_id,updated);
'''


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str, allow_nan=False).encode()).hexdigest()


def profile_hash(profile):
    return fingerprint(asdict(profile))


class ProjectStore:
    def __init__(self, database):
        self.database = database

    def create(self, run_id, job_id, actor_id, profile, baseline, prompt):
        try:
            with self.database.transaction() as c:
                c.execute('INSERT INTO project_runs(run_id,job_id,actor_id,profile_id,profile_hash,baseline,prompt_hash,status,updated) VALUES(?,?,?,?,?,?,?,?,?)',
                    (run_id, job_id, actor_id, profile.profile_id, profile_hash(profile), baseline, fingerprint(prompt), 'ready', time.time()))
                self._event(c, run_id, 'ready', 0, {})
            return True
        except sqlite3.IntegrityError:
            return False

    def _event(self, c, run_id, status, attempt, evidence):
        now = time.time()
        c.execute('UPDATE project_runs SET status=?,attempt=?,updated=? WHERE run_id=?', (status, attempt, now, run_id))
        c.execute('INSERT INTO project_events(run_id,status,attempt,observed,evidence_json) VALUES(?,?,?,?,?)',
                  (run_id, status, attempt, now, json.dumps(evidence, sort_keys=True)))

    def event(self, run_id, status, attempt, evidence=None, *, session_id=None, report=None):
        with self.database.transaction() as c:
            if session_id is not None:
                c.execute('UPDATE project_runs SET session_id=? WHERE run_id=?', (session_id, run_id))
            if report is not None:
                c.execute('UPDATE project_runs SET report_json=? WHERE run_id=?', (json.dumps(report, sort_keys=True), run_id))
            self._event(c, run_id, status, attempt, evidence or {})

    def get(self, run_id, actor_id):
        with self.database.connect() as c:
            row = c.execute('SELECT * FROM project_runs WHERE run_id=? AND actor_id=?', (run_id, actor_id)).fetchone()
            return dict(row) if row else None

    def observation(self, run_id, evidence):
        """Append a read-only provider observation without overwriting newer job state."""
        with self.database.transaction() as c:
            row = c.execute('SELECT attempt FROM project_runs WHERE run_id=?', (run_id,)).fetchone()
            if row:
                c.execute('INSERT INTO project_events(run_id,status,attempt,observed,evidence_json) VALUES(?,?,?,?,?)',
                          (run_id, 'provider_observed', row['attempt'], time.time(), json.dumps(evidence, sort_keys=True)))

    def reports(self, actor_id):
        with self.database.connect() as c:
            rows = c.execute('SELECT run_id,job_id,profile_id,status,baseline,attempt,report_json FROM project_runs WHERE actor_id=? ORDER BY updated DESC LIMIT 100', (actor_id,)).fetchall()
            return tuple({**dict(row), 'report': json.loads(row['report_json'])} for row in rows)

    def reconcile_jobs(self):
        """Use P06's ownership/recovery decision; never invent another scheduler."""
        with self.database.transaction() as c:
            rows = c.execute("SELECT p.run_id,p.attempt,j.status FROM project_runs p JOIN jobs j ON p.job_id=j.job_id "
                "WHERE j.status IN ('unknown_reconcile','cancelled') AND p.status NOT IN ('unknown_reconcile','cancelled','verified','failed')").fetchall()
            for row in rows:
                self._event(c, row['run_id'], row['status'], row['attempt'], {})
