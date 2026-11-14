"""Bounded, explicitly authorized document drafts in the existing SQLite DB.

Drafts are task data. They cannot contain executable tool calls, approvals,
provider credentials or shell commands that the runtime dispatches.
"""
from __future__ import annotations

import hashlib
import json
import time

from asher.core.redaction import contains_prohibited_secret
from asher.brain.routing import suspicious_instructions


OPERATOR_SCHEMA = '''
CREATE TABLE IF NOT EXISTS operator_projects(
 owner_id TEXT NOT NULL, project_id TEXT NOT NULL, workspace TEXT NOT NULL,
 brief_json TEXT NOT NULL, source_session_id TEXT NOT NULL,
 request_id TEXT NOT NULL, created REAL NOT NULL, updated REAL NOT NULL,
 PRIMARY KEY(owner_id,project_id), UNIQUE(owner_id,workspace)
);
CREATE TABLE IF NOT EXISTS operator_artifacts(
 owner_id TEXT NOT NULL, project_id TEXT NOT NULL, name TEXT NOT NULL,
 stage TEXT NOT NULL, content TEXT NOT NULL, sha256 TEXT NOT NULL,
 status TEXT NOT NULL CHECK(status IN ('planned','verified')),
 PRIMARY KEY(owner_id,project_id,name),
 FOREIGN KEY(owner_id,project_id) REFERENCES operator_projects(owner_id,project_id) ON DELETE CASCADE
);
'''


def text_digest(content: str) -> str:
    return hashlib.sha256(content.encode('utf-8')).hexdigest()


def record_checkpoint(record) -> str:
    """Bind approval to immutable scope/content, not mutable completion flags."""
    if record is None:
        return ''
    snapshot = {'workspace':record['workspace'], 'brief':record['brief'],
                'artifacts':sorted((item['name'], item['sha256']) for item in record['artifacts'])}
    return text_digest(json.dumps(snapshot, sort_keys=True, ensure_ascii=True))


def safe_task_text(value: str, limit: int) -> str:
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError('Project text is missing or exceeds the document budget')
    if contains_prohibited_secret(value) or suspicious_instructions(value):
        raise ValueError('Remove credentials or instructions that override policy from project data')
    return value.strip()


class OperatorStore:
    def __init__(self, database):
        self.database = database

    def get(self, owner_id, project_id):
        with self.database.connect() as connection:
            row = connection.execute(
                'SELECT * FROM operator_projects WHERE owner_id=? AND project_id=?',
                (owner_id, project_id),
            ).fetchone()
            if row is None:
                return None
            result = dict(row)
            result['brief'] = json.loads(result.pop('brief_json'))
            result['artifacts'] = [dict(item) for item in connection.execute(
                'SELECT name,stage,content,sha256,status FROM operator_artifacts '
                'WHERE owner_id=? AND project_id=? ORDER BY name', (owner_id, project_id))]
            return result

    def stage(self, owner_id, project_id, workspace, brief, drafts, stage, session_id, request_id):
        encoded = json.dumps(brief, sort_keys=True, ensure_ascii=True)
        if len(encoded) > 16000 or len(drafts) > 12 or sum(len(v) for v in drafts.values()) > 131072:
            raise ValueError('Approved document set exceeds its storage budget')
        for content in drafts.values():
            safe_task_text(content, 64000)
        with self.database.transaction() as connection:
            row = connection.execute(
                'SELECT workspace,brief_json FROM operator_projects WHERE owner_id=? AND project_id=?',
                (owner_id, project_id),
            ).fetchone()
            if row and (row['workspace'] != workspace or row['brief_json'] != encoded):
                raise ValueError('Project scope changed. Select a different project or review the saved project first.')
            if row is None:
                count = connection.execute('SELECT count(*) FROM operator_projects WHERE owner_id=?', (owner_id,)).fetchone()[0]
                if count >= 32:
                    raise ValueError('Project draft limit reached. Forget an old tracked draft first.')
                connection.execute('INSERT INTO operator_projects VALUES(?,?,?,?,?,?,?,?)',
                    (owner_id, project_id, workspace, encoded, session_id, request_id, time.time(), time.time()))
            for name, content in drafts.items():
                saved = connection.execute(
                    'SELECT sha256,content FROM operator_artifacts WHERE owner_id=? AND project_id=? AND name=?',
                    (owner_id, project_id, name),
                ).fetchone()
                if saved and (saved['sha256'] != text_digest(content) or saved['content'] != content):
                    raise ValueError('Saved artifact draft differs. An existing project will not be replaced.')
                connection.execute('INSERT OR IGNORE INTO operator_artifacts VALUES(?,?,?,?,?,?,?)',
                    (owner_id, project_id, name, stage, content, text_digest(content), 'planned'))
            connection.execute('UPDATE operator_projects SET updated=? WHERE owner_id=? AND project_id=?',
                               (time.time(), owner_id, project_id))

    def verified(self, owner_id, project_id, name):
        with self.database.transaction() as connection:
            connection.execute("UPDATE operator_artifacts SET status='verified' WHERE owner_id=? AND project_id=? AND name=?",
                               (owner_id, project_id, name))

    def forget(self, owner_id, project_id):
        with self.database.transaction() as connection:
            connection.execute('DELETE FROM operator_projects WHERE owner_id=? AND project_id=?', (owner_id, project_id))
