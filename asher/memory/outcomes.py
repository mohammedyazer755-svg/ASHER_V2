"""Reviewable historical task evidence; no raw prompts or automatic saving."""
import json
import re

from asher.agent.project_store import ProjectStore, fingerprint
from asher.memory.store import project_scope


def outcome_draft(database, actor_id, project_id, run_id):
    scope = project_scope(project_id)
    if not scope:
        raise ValueError('Select a project before reviewing task memory')
    row = ProjectStore(database).get(run_id, actor_id)
    if not row or project_scope(row['profile_id']) != scope or row['status'] != 'verified':
        raise PermissionError('A verified task owned by this project/session actor is required')
    if len(row['report_json']) > 65536:
        raise ValueError('Task report exceeds the memory review budget')
    report = json.loads(row['report_json'])
    tests = report.get('tests', [])
    paths = report.get('paths', [])
    if (report.get('status') != 'verified' or not tests or len(tests) > 4 or
            not all(t.get('passed') is True and t.get('exit_code') == 0 and t.get('test_count', 0) > 0 for t in tests) or
            not re.fullmatch('[a-f0-9]{40,64}', row['baseline']) or
            not re.fullmatch('[a-f0-9]{64}', str(report.get('fingerprint', ''))) or
            not isinstance(paths, list) or len(paths) > 128 or not all(isinstance(p, str) for p in paths)):
        raise ValueError('Task evidence is incomplete or inconsistent')
    summary = ('Historical approved project checks passed for baseline ' + row['baseline'] + '. '
               + str(sum(t['test_count'] for t in tests)) + ' tests; '
               + str(len(paths)) + ' changed paths. Diff fingerprint ' + report['fingerprint']
               + '. This records past checks, not current worktree state or arbitrary goal completion.')
    return {'project_id': scope, 'run_id': run_id, 'summary': summary,
            'report_hash': fingerprint({'profile': row['profile_hash'], 'report': report, 'status': row['status']})}
