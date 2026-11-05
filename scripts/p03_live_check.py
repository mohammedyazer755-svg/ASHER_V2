"""Explicit owner-present Windows check; real registry, real OS, no auth fixtures.

Only newly observed Calculator/Notepad windows may be closed. File actions use
the production Windows Hello adapter. Reports contain no window titles or data.
"""
from __future__ import annotations

import argparse
from dataclasses import replace
import json
from pathlib import Path
import sys
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asher.agent.controller import CompanionController
from asher.config import AsherConfig
from asher.core.redaction import redact_text
from asher.tools.windows import visible_windows
from asher.types import ActionOutcome, ExecutionPlan, PlanStep, ToolCall


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', action='store_true', required=True, help='Owner is present and authorizes the disposable live check')
    parser.add_argument('--with-files', action='store_true', help='Request actual Windows Hello for each disposable file action')
    parser.add_argument('--files-only', action='store_true', help='Resume only the owner-approved file check; do not replay native window/volume actions')
    args = parser.parse_args()
    if args.files_only and not args.with_files:
        parser.error('--files-only requires --with-files')
    root = Path(__file__).resolve().parents[1] / 'logs' / 'p03' / ('live-' + uuid4().hex[:10])
    companion = CompanionController(replace(AsherConfig.load(root), dry_run=False))
    companion.planner.ollama = companion.planner.openai = None
    session = companion.create_owner_session()
    records = []
    print('LIVE_PROFILE=' + str(root), flush=True)

    def step(name, arguments):
        updates = companion.loop.start(ExecutionPlan('Owner-present disposable P03 check',
            (PlanStep(ToolCall(name, arguments), name),)), session, dry_run=False)
        if updates[-1].outcome is ActionOutcome.WAITING_OWNER:
            print('OWNER_ACTION: Complete Windows Hello for ' + name + '; no authentication is automated.', flush=True)
            reply = companion.approve(updates[-1].confirmation_id, session, device_authenticated=True)
            updates = list(reply.updates)
        result = next((update.result for update in reversed(updates) if update.result is not None), None)
        outcome = updates[-1].outcome
        record = {'tool': name, 'outcome': outcome.value, 'request_id': updates[-1].request_id,
                  'message': redact_text(updates[-1].message),
                  'grade': result.verification.grade.value if result and result.verification else 'not_observed',
                  'method': result.verification.method if result and result.verification else '',
                  'evidence': [{'id': item.evidence_id, 'source': item.source, 'observed_at': item.observed_at.isoformat()}
                               for item in result.verification.evidence] if result and result.verification else []}
        records.append(record)
        print(json.dumps(record), flush=True)
        if companion.loop.active is not None:
            companion.loop.cancel('Live check did not obtain an executable approval')
        return result, outcome

    def native_checks():
        step('app.windows', {})
        initial_audio, audio_outcome = step('system.audio_state', {})
        if initial_audio and audio_outcome is ActionOutcome.VERIFIED:
            baseline = round(initial_audio.evidence[0].data['volume'] * 100)
            target = baseline + 5 if baseline <= 95 else baseline - 5
            try:
                step('system.set_volume', {'percent': target})
            finally:
                step('system.set_volume', {'percent': baseline})
        for app in ('Calculator', 'Notepad'):
            before = {handle for handle, _ in visible_windows()}
            result, outcome = step('app.open', {'app_name': app})
            handle = next((item.data.get('window_handle') for item in result.evidence if item.kind == 'window_observed'), None) if result else None
            if not handle or handle in before:
                print('SKIPPED: No new disposable window established for ' + app, flush=True)
                continue
            try:
                step('app.focus', {'app_name': app, 'window_handle': handle})
            finally:
                step('app.close', {'app_name': app, 'window_handle': handle})
    try:
        if not args.files_only:
            native_checks()
        if args.with_files:
            folder = root / 'test-files'
            source, copy, moved = folder / 'source.txt', folder / 'copy.txt', folder / 'moved.txt'
            actions = [('files.mkdir', {'path': str(folder)}),
                       ('files.write_text', {'path': str(source), 'content': 'ASHER P03 disposable sample\n'}),
                       ('files.copy', {'source': str(source), 'destination': str(copy)}),
                       ('files.move', {'source': str(copy), 'destination': str(moved)})]
            for name, arguments in actions:
                _, outcome = step(name, arguments)
                if outcome is not ActionOutcome.VERIFIED:
                    print('FILES_PAUSED: Production authentication or verification was not completed.', flush=True)
                    break
    finally:
        report = {'source': 'real_windows_no_mocks', 'actions': records,
                  'verified_count': sum(record['outcome'] == 'verified' for record in records),
                  'files_requested': args.with_files,
                  'native_checks_passed': all(record['outcome'] == 'verified' for record in records if not record['tool'].startswith('files.'))}
        (root / 'live-report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        print('REPORT=' + str(root / 'live-report.json'), flush=True)
    return 0 if report['native_checks_passed'] and (args.files_only or report['verified_count'] >= 5) and (not args.with_files or all(
        any(record['tool'] == tool and record['outcome'] == 'verified' for record in records)
        for tool in ('files.mkdir', 'files.write_text', 'files.copy', 'files.move'))) else 1


if __name__ == '__main__':
    raise SystemExit(main())
