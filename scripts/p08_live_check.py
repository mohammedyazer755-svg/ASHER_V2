"""Opt-in disposable Codex smoke using real policy and Windows Hello, not fake auth."""
import argparse
from dataclasses import asdict, replace
import json
from pathlib import Path
import sys
import uuid

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from asher.agent.antigravity_adapter import AntigravityAdapter
from asher.agent.codex_adapter import CodexAdapter
from asher.agent.controller import CompanionController
from asher.agent.project_contracts import ProjectProfile, TestCommand
from asher.config import AsherConfig
from asher.storage import Database
from asher.testing.project_fixture import seed_repository, fixture_plan
from asher.types import ActionOutcome


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--probe', action='store_true', help='Read-only local CLI/version probes; no provider submission')
    parser.add_argument('--live', action='store_true', help='Send only disposable fixture source to Codex after Windows Hello')
    args = parser.parse_args()
    if args.probe == args.live:
        parser.error('Choose exactly one of --probe or --live')
    base = Path(__file__).resolve().parents[1] / 'logs' / 'p08'
    base.mkdir(parents=True, exist_ok=True)
    if args.probe:
        database = Database(base / 'probe.db')
        print(json.dumps({'codex': asdict(CodexAdapter(database).probe_capabilities()),
                          'antigravity': asdict(AntigravityAdapter().probe_capabilities())}, indent=2))
        return 0
    root = base / ('live-' + uuid.uuid4().hex[:12])
    repo = seed_repository(root / 'repo').resolve()
    profile = ProjectProfile('fixture', repo, 'fixture', repo, ('app.py',), (TestCommand.unittest(),),
                             adapter='codex', allow_cloud=True, wall_seconds=120)
    config = replace(AsherConfig.load(root / 'runtime'), dry_run=False)
    controller = CompanionController(config, project_profiles=(profile,))
    controller.planner.ollama = controller.planner.openai = None
    session = controller.create_owner_session()
    caps = controller.project_capabilities(session)
    if not caps['codex']['submit']:
        print(json.dumps({'status': 'unsupported', 'capabilities': caps}, indent=2))
        return 2
    plan = fixture_plan()
    pending = controller.loop.start(plan, session, dry_run=False)[-1]
    if not pending.confirmation_id:
        raise RuntimeError('Sensitive live task did not produce the required approval')
    print(json.dumps({'status': 'waiting_owner', 'fixture': str(repo), 'provider': 'codex',
          'allowed_files': ['app.py'], 'cloud_context': 'Synthetic app.py source and scoped goal only',
          'test_command': profile.test_commands[0].argv,
          'next_action': 'Complete the Windows Hello prompt yourself.'}), flush=True)
    reply = controller.approve(pending.confirmation_id, session, device_authenticated=True)
    reports = controller.project_reports(session)
    adapter = controller.registry.project_supervisor.adapters['codex']
    attempt = None
    if reports:
        row = controller.registry.project_supervisor.store.get(reports[0]['run_id'], session.actor.user_id)
        attempt = adapter.store.latest(row['session_id'])
    report = {'outcome': reply.outcome.value if reply.outcome else None, 'message': reply.text,
              'capabilities': caps, 'reports': reports, 'attempt': attempt,
              'fixture': str(repo), 'authentication': 'real WindowsHelloAuthenticator; no test injection'}
    (root / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))
    print('Report: ' + str(root / 'report.json'))
    return 0 if reply.outcome is ActionOutcome.VERIFIED else 1


if __name__ == '__main__':
    raise SystemExit(main())
