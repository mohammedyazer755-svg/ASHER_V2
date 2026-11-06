"""Real process-crash checks with recorded Codex events, never a live provider."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asher.agent.codex_adapter import CodexAdapter, SUPPORTED_VERSION
from asher.agent.project_contracts import AgentCapabilities, AgentStatus, ProjectProfile, TestCommand
from asher.core.cancellation import CancellationToken
from asher.storage import Database
from asher.testing.project_fixture import seed_repository, GOOD

STAGES = ('submission_intent', 'session_observed', 'provider_returned', 'patch_intent', 'patch_applied')
BASE = Path(__file__).resolve().parents[1] / 'logs' / 'p08'


def worker(root, stage):
    repo = (root / 'repo').resolve()
    profile = ProjectProfile('crash', repo, 'fixture', repo, ('app.py',), (TestCommand.unittest(),),
                             adapter='codex', allow_cloud=True)
    def replay(argv, prompt, cwd, token, seconds, emit):
        emit({'type': 'thread.started', 'thread_id': '0199a213-81c0-7800-8aa1-bbab2a035a53'})
        emit({'type': 'item.completed', 'item': {'type': 'agent_message',
             'text': json.dumps({'files': [{'path': 'app.py', 'content': GOOD}]})}})
        emit({'type': 'turn.completed'})
        return 0
    adapter = CodexAdapter(Database(root / 'state.db'), runner=replay)
    adapter.probe_capabilities = lambda: AgentCapabilities(live=True, provider='codex', version=SUPPORTED_VERSION)
    session = adapter.open_session(profile)
    (root / 'session.txt').write_text(session, encoding='ascii')
    def crash(checkpoint, _):
        if checkpoint == stage:
            os._exit(80 + STAGES.index(stage))
    adapter.fault = crash
    adapter.submit(session, 'Repair synthetic addition', 'crash-key', CancellationToken())
    raise AssertionError('Crash checkpoint was not reached')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--worker', type=Path)
    parser.add_argument('--stage', choices=STAGES)
    parser.add_argument('--run', action='store_true')
    args = parser.parse_args()
    if args.worker:
        root = args.worker.resolve()
        if not root.is_relative_to(BASE.resolve()) or not args.stage:
            parser.error('Worker must use a dedicated P08 fixture folder and checkpoint')
        worker(root, args.stage)
    elif args.run:
        root = BASE / ('restart-' + uuid.uuid4().hex[:12])
        report = []
        for stage in STAGES:
            directory = root / stage
            seed_repository(directory / 'repo')
            process = subprocess.run([sys.executable, '-B', __file__, '--worker', str(directory), '--stage', stage],
                                     timeout=20, capture_output=True)
            if process.returncode != 80 + STAGES.index(stage):
                raise AssertionError('Worker failed before the intended checkpoint')
            adapter = CodexAdapter(Database(directory / 'state.db'), runner=lambda *a: (_ for _ in ()).throw(AssertionError('No replay')))
            session = (directory / 'session.txt').read_text(encoding='ascii')
            status = adapter.reconcile(session).status
            assert status is AgentStatus.UNKNOWN
            try:
                adapter.submit(session, 'Repair synthetic addition', 'crash-key', CancellationToken())
            except ValueError:
                pass
            else:
                raise AssertionError('Restart submitted without reconciliation')
            changed = (directory / 'repo' / 'app.py').read_text() == GOOD
            assert changed == (stage == 'patch_applied')
            report.append({'checkpoint': stage, 'exit_code': process.returncode,
                           'reopened_status': status.value, 'patch_present': changed, 'replayed': False})
        (root / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(json.dumps(report, indent=2))
        print('Report: ' + str(root / 'report.json'))
    else:
        parser.error('Use --run for disposable process crash fixtures')


if __name__ == '__main__':
    main()
