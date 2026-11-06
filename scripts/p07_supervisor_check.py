"""P07 Windows-capable fixture demo and real process-crash checks; no live agent."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

REPOSITORY = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPOSITORY))
from asher.testing.project_fixture import (seed_repository, fixture_controller, scenario_turns,
                                          execute_fixture, fixture_plan, GOOD)


def worker(root, stage):
    if not root.resolve().is_relative_to((REPOSITORY / 'logs' / 'p07').resolve()):
        raise ValueError('Crash workers require a disposable P07 fixture directory')
    controller, adapter, _ = fixture_controller(root, scenario_turns('good'))
    if stage == 'recover':
        session = controller.create_owner_session()
        reply = controller.recover_job(fixture_plan(), session)
        saved = controller.project_reports(session)[0]
        return {'job_status': controller.jobs.list_jobs(session.actor.user_id)[0]['status'],
                'project_status': saved['status'], 'outcome': reply.outcome.value,
                'new_submissions': adapter.submissions,
                'good_patch_present': (root / 'repo' / 'app.py').read_text() == GOOD}
    codes = {'created': 81, 'submission_intent': 82, 'submitted': 83, 'checked': 84}
    def crash(point, identity):
        if point == stage:
            os._exit(codes[point])
    controller.registry.project_supervisor.fault = crash
    execute_fixture(controller)
    raise AssertionError('Crash checkpoint was not reached')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--worker', nargs=2, metavar=('ROOT', 'STAGE'))
    args = parser.parse_args()
    if args.worker:
        root, stage = args.worker
        if stage not in {'created', 'submission_intent', 'submitted', 'checked', 'recover'}:
            parser.error('Unknown fixture checkpoint')
        print(json.dumps(worker(Path(root), stage)))
        return 0
    if not args.run:
        parser.error('Explicit --run required; only disposable mock fixtures will run')
    root = REPOSITORY / 'logs' / 'p07' / ('demo-' + uuid4().hex[:10])
    root.mkdir(parents=True)
    reports = []
    expected = {'good': 'verified', 'bad': 'failed', 'scope': 'failed', 'quota': 'paused', 'repair': 'verified'}
    for scenario in expected:
        case = root / scenario
        seed_repository(case / 'repo')
        controller, adapter, _ = fixture_controller(case, scenario_turns(scenario), retries=1 if scenario == 'repair' else 0)
        reply, session = execute_fixture(controller)
        record = {'scenario': scenario, 'outcome': reply.outcome.value, 'submissions': adapter.submissions,
                  'report': controller.project_reports(session)[0]}
        record['passed'] = record['outcome'] == expected[scenario] and record['submissions'] == (2 if scenario == 'repair' else 1)
        reports.append(record)
        print(json.dumps(record), flush=True)
        controller.loop.cancel()
    for stage, code in [('created', 81), ('submission_intent', 82), ('submitted', 83), ('checked', 84)]:
        case = root / ('crash-' + stage)
        seed_repository(case / 'repo')
        command = [sys.executable, '-B', __file__, '--worker', str(case)]
        crashed = subprocess.run(command + [stage], capture_output=True, text=True, timeout=30)
        reopened = subprocess.run(command + ['recover'], capture_output=True, text=True, timeout=30)
        if crashed.returncode != code or reopened.returncode:
            raise RuntimeError('Fixture worker failure: ' + str((crashed.returncode, reopened.returncode)))
        state = json.loads(reopened.stdout)
        record = {'checkpoint': stage, 'crash_exit': crashed.returncode, 'reopen_exit': reopened.returncode, **state}
        record['passed'] = (state['job_status'] == state['project_status'] == 'unknown_reconcile'
            and state['new_submissions'] == 0 and state['good_patch_present'] == (stage in {'submitted', 'checked'}))
        reports.append(record)
        print(json.dumps(record), flush=True)
    (root / 'report.json').write_text(json.dumps(reports, indent=2), encoding='utf-8')
    print('Report: ' + str(root / 'report.json'))
    return 0 if all(row['passed'] for row in reports) else 1


if __name__ == '__main__':
    raise SystemExit(main())
