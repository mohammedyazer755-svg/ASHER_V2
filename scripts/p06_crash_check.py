"""Disposable P06 process-crash fixture; never sends a real message or agent task."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asher.agent.jobs import JobStore
from asher.agent.loop import AgentLoop
from asher.security.audit import AuditLog
from asher.security.confirmations import ConfirmationStore
from asher.security.policy import PolicyEngine, ToolPolicy
from asher.security.sessions import SessionManager
from asher.security.users import UserStore
from asher.storage import Database
from asher.tools.registry import ToolDefinition, ToolRegistry, successful_result
from asher.types import AuthMethod, RiskLevel, Evidence, EvidenceGrade, VerificationResult, ExecutionPlan, PlanStep, ToolCall


def fixture(root, kind, stage):
    root.mkdir(parents=True, exist_ok=True)
    marker = root / 'external-effect.txt'
    def fault(point, *_):
        if point == stage:
            os._exit({'created': 70, 'dispatching': 71, 'effect_returned': 72, 'acknowledged': 73}[point])
    store = JobStore(Database(root / 'asher.db'), fault=fault)
    confirmations = ConfirmationStore()
    audit = AuditLog(root / 'audit.jsonl')
    registry = ToolRegistry(policy=PolicyEngine(), confirmations=confirmations, audit=audit)
    tool_name = 'fixture.' + kind
    def handler(args, context):
        if kind != 'read':
            # An append models a non-idempotent external submission/file change.
            # The marker is the only effect; it is local disposable test data.
            with marker.open('a', encoding='utf-8') as output:
                output.write('effect\n')
                output.flush()
                os.fsync(output.fileno())
        return successful_result(context.metadata['call_id'], tool_name, 'Fixture returned', (Evidence('fixture', 'Fixture response'),))
    def verify(args, context, result):
        count = len(marker.read_text().splitlines()) if marker.exists() else 0
        grade = EvidenceGrade.CONFIRMED if count == (0 if kind == 'read' else 1) else EvidenceGrade.CONTRADICTED
        return VerificationResult(grade, 'Fixture independently observed', 'fixture.readback',
                                  (Evidence('readback', 'Disposable marker observed', {'count': count}, source='fixture.filesystem'),))
    registry.register(ToolDefinition(tool_name, 'Disposable simulated task',
        {'type': 'object', 'properties': {}, 'additionalProperties': False},
        ToolPolicy('public_web', RiskLevel.HARMLESS_LOCAL), 2, handler, lambda a: ('fixture', 'fixture', {}),
        verifier=verify, idempotent=kind == 'read', expected_postcondition='Fixture independently observed', verification_method='fixture.readback'))
    plan = ExecutionPlan('Disposable crash fixture', (PlanStep(ToolCall(tool_name, call_id='fixture-call'),
                         'Fixture step', step_id='fixture-step'),), plan_id='fixture-job')
    owner = UserStore(store.database).ensure_owner('Fixture owner')
    session = SessionManager().create(owner, AuthMethod.LOCAL_UI)
    loop = AgentLoop(registry, confirmations, audit, jobs=store)
    updates = loop.recover(plan, session) if stage == 'recover' else loop.start(plan, session, dry_run=False)
    return {'status': store.list_jobs(owner.user_id)[0]['status'],
            'last_update': updates[-1].status,
            'effects': len(marker.read_text().splitlines()) if marker.exists() else 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true')
    parser.add_argument('--worker', nargs=3, metavar=('ROOT', 'KIND', 'STAGE'))
    args = parser.parse_args()
    if args.worker:
        root, kind, stage = args.worker
        if kind not in {'send', 'file_change', 'read'} or stage not in {'created', 'dispatching', 'effect_returned', 'acknowledged', 'recover'}:
            parser.error('Unknown fixture')
        print(json.dumps(fixture(Path(root), kind, stage)))
        return 0
    if not args.run:
        parser.error('Explicit --run required')
    root = Path(__file__).resolve().parents[1] / 'logs' / 'p06' / ('crash-' + uuid4().hex[:10])
    root.mkdir(parents=True)
    rows = []
    for kind in ('send', 'file_change', 'read'):
        for stage, code in [('created', 70), ('dispatching', 71), ('effect_returned', 72), ('acknowledged', 73)]:
            case = root / (kind + '-' + stage)
            command = [sys.executable, '-B', __file__, '--worker', str(case), kind]
            crashed = subprocess.run(command + [stage], capture_output=True, text=True, timeout=15)
            reopened = subprocess.run(command + ['recover'], capture_output=True, text=True, timeout=15)
            if crashed.returncode != code or reopened.returncode:
                raise RuntimeError('Crash fixture failed: ' + crashed.stderr + reopened.stderr)
            result = json.loads(reopened.stdout)
            expected = 'unknown_reconcile' if kind != 'read' and stage in ('dispatching', 'effect_returned') else 'verified'
            expected_effects = 0 if kind == 'read' or stage == 'dispatching' else 1
            passed = result['status'] == expected and result['effects'] == expected_effects
            rows.append({'kind': kind, 'checkpoint': stage, 'crash_exit': code, 'recovery_exit': reopened.returncode, **result, 'passed': passed})
            print(json.dumps(rows[-1]), flush=True)
    (root / 'report.json').write_text(json.dumps(rows, indent=2), encoding='utf-8')
    print('Report: ' + str(root / 'report.json'))
    return 0 if all(r['passed'] for r in rows) else 1


if __name__ == '__main__':
    raise SystemExit(main())
