"""P08 provider fixtures. No external agent or authentication is used by this suite."""
from dataclasses import replace
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch

from asher.agent.antigravity_adapter import AntigravityAdapter
from asher.agent.codex_adapter import CodexAdapter, SUPPORTED_VERSION, DISABLED_FEATURES
from asher.agent.codex_transport import run_jsonl, cli_environment
from asher.agent.project_contracts import AgentCapabilities, AgentStatus, ProjectProfile, TestCommand
from asher.agent.provider_store import ProviderStore
from asher.core.cancellation import CancellationToken, CancelledError
from asher.storage import Database, SCHEMA_VERSION
from asher.testing.project_fixture import (seed_repository, fixture_controller, execute_fixture,
                                          scenario_turns, GOOD, BAD)
from asher.types import ActionOutcome


CAPS = AgentCapabilities(live=True, provider='codex', version=SUPPORTED_VERSION, continuation=False)
THREAD = '0199a213-81c0-7800-8aa1-bbab2a035a53'


class CodingAdapterTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='asher-p08-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.repo = seed_repository(self.root / 'repo').resolve()
        self.db = Database(self.root / 'state.db')
        self.profile = ProjectProfile('fixture', self.repo, 'fixture', self.repo, ('app.py',),
            (TestCommand.unittest(),), adapter='codex', allow_cloud=True)
        self.calls = []

    def runner(self, argv, prompt, cwd, token, seconds, emit):
        self.calls.append((argv, prompt))
        emit({'type': 'thread.started', 'thread_id': THREAD})
        emit({'type': 'turn.started'})
        emit({'type': 'item.completed', 'item': {'type': 'agent_message',
              'text': json.dumps({'files': [{'path': 'app.py', 'content': GOOD}]})}})
        emit({'type': 'turn.completed'})
        return 0

    def adapter(self, runner=None):
        adapter = CodexAdapter(self.db, executable='C:/fixture/codex.exe', runner=runner or self.runner)
        adapter.probe_capabilities = lambda: CAPS
        return adapter

    def test_version_and_flags_probed_fail_closed(self):
        adapter = CodexAdapter(self.db, executable='C:/fixture/codex.exe')
        help_text = '--json --output-schema --sandbox --ignore-user-config'
        features = '\n'.join(f'{name} stable true' for name in DISABLED_FEATURES)
        with patch.object(adapter, '_probe', side_effect=['codex-cli ' + SUPPORTED_VERSION, help_text, features]):
            caps = adapter.probe_capabilities()
        self.assertTrue(caps.submit)
        self.assertFalse(caps.resume)
        self.assertFalse(caps.restart_status)
        self.assertFalse(caps.rate_limits)
        for version in ['codex-cli 0.1.0', 'unrecognized', 'codex-cli ' + SUPPORTED_VERSION + '-other']:
            with patch.object(adapter, '_probe', return_value=version):
                self.assertFalse(adapter.probe_capabilities().submit)
        with patch.object(adapter, '_probe', side_effect=['codex-cli ' + SUPPORTED_VERSION, help_text, '']):
            self.assertFalse(adapter.probe_capabilities().submit)

    def test_cloud_consent_and_wrong_adapter_denied(self):
        with self.assertRaises(ValueError): replace(self.profile, allow_cloud=False)
        with self.assertRaises(ValueError): self.adapter().open_session(replace(self.profile, adapter='mock'))

    def test_configured_provider_is_probed_at_supervisor_startup(self):
        from asher.agent.project_supervisor import ProjectSupervisor
        adapter = self.adapter()
        with patch.object(adapter, 'probe_capabilities', return_value=CAPS) as probe:
            supervisor = ProjectSupervisor(self.db, (self.profile,), {'codex': adapter})
        probe.assert_called_once_with()
        self.assertEqual(supervisor.startup_capabilities['codex']['version'], SUPPORTED_VERSION)
        self.assertEqual(self.calls, [])

    def test_live_proposal_goes_through_existing_policy_and_independent_tests(self):
        controller, _, _ = fixture_controller(self.root, scenario_turns('good'))
        supervisor = controller.registry.project_supervisor
        adapter = CodexAdapter(controller.database, executable='C:/fixture/codex.exe', runner=self.runner)
        adapter.probe_capabilities = lambda: CAPS
        supervisor.profiles['fixture'] = self.profile
        supervisor.adapters['codex'] = adapter
        reply, session = execute_fixture(controller)
        self.assertEqual(reply.outcome, ActionOutcome.VERIFIED)
        report = controller.project_reports(session)[0]
        self.assertEqual(report['report']['provider'], 'codex')
        self.assertEqual(report['report']['tests'][0]['test_count'], 1)
        self.assertEqual(len(self.calls), 1)
        saved = adapter.store.latest(supervisor.store.get(report['run_id'], session.actor.user_id)['session_id'])
        self.assertEqual(saved['provider_session'], THREAD)
        self.assertEqual(saved['status'], 'complete')
        self.assertNotIn('return a + b', saved['evidence_json'])
        self.assertEqual(controller.reconcile_project(report['run_id'], session)['observed_status'], 'complete')
        with self.assertRaises(PermissionError): controller.reconcile_project(report['run_id'], controller.create_guest_session())

    def test_submission_intent_precedes_provider_and_reopen_never_resends(self):
        adapter = self.adapter()
        session = adapter.open_session(self.profile)
        def fail(stage, _):
            if stage == 'submission_intent': raise RuntimeError('simulated crash')
        adapter.fault = fail
        with self.assertRaises(RuntimeError): adapter.submit(session, 'repair', 'key', CancellationToken())
        self.assertEqual(adapter.store.latest(session)['status'], 'submission_intent')
        reopened = CodexAdapter(Database(self.db.path), runner=self.runner)
        self.assertEqual(reopened.reconcile(session).status, AgentStatus.UNKNOWN)
        with self.assertRaises(ValueError): reopened.submit(session, 'repair', 'key', CancellationToken())
        self.assertEqual(self.calls, [])

    def test_reconciliation_observation_cannot_overwrite_newer_outcome(self):
        controller, adapter, _ = fixture_controller(self.root, scenario_turns('good'))
        reply, session = execute_fixture(controller)
        self.assertEqual(reply.outcome, ActionOutcome.VERIFIED)
        supervisor = controller.registry.project_supervisor
        row = supervisor.store.get('fixture-project-call', session.actor.user_id)
        stale = {**row, 'status': 'running'}
        with patch.object(supervisor.store, 'get', return_value=stale):
            controller.reconcile_project('fixture-project-call', session)
        self.assertEqual(supervisor.store.get('fixture-project-call', session.actor.user_id)['status'], 'verified')

    def test_patch_checkpoint_fault_never_blindly_reapplies(self):
        adapter = self.adapter()
        session = adapter.open_session(self.profile)
        def fail(stage, _):
            if stage == 'patch_applied': raise RuntimeError('simulated lost acknowledgment')
        adapter.fault = fail
        with self.assertRaises(ValueError): adapter.submit(session, 'repair', 'key', CancellationToken())
        self.assertEqual((self.repo / 'app.py').read_text(), GOOD)
        for key in ['key', 'new-key']:
            with self.assertRaises(ValueError): adapter.submit(session, 'repair', key, CancellationToken())
        self.assertEqual(len(self.calls), 1)

    def test_key_binding_is_durable_and_concurrent(self):
        store = ProviderStore(self.db)
        session = store.open('codex', SUPPORTED_VERSION, self.profile)
        results = []
        workers = [threading.Thread(target=lambda: results.append(store.begin(session, 'same', 'prompt'))) for _ in range(5)]
        for t in workers: t.start()
        for t in workers: t.join()
        self.assertEqual(results.count(True), 1)
        reopened = ProviderStore(Database(self.db.path))
        self.assertFalse(reopened.begin(session, 'same', 'prompt'))
        with self.assertRaises(ValueError): reopened.begin(session, 'same', 'changed prompt')

    def test_quota_checkpoint_cooldown_and_expiry_do_not_resubmit(self):
        def quota(argv, prompt, cwd, token, seconds, emit):
            self.calls.append(1)
            emit({'type': 'thread.started', 'thread_id': THREAD})
            emit({'type': 'turn.failed', 'error': {'message': '429 quota exceeded password=synthetic-fixture'}})
            return 1
        adapter = self.adapter(quota)
        now = [100.]
        adapter.store.clock = lambda: now[0]
        session = adapter.open_session(self.profile)
        adapter.submit(session, 'repair', 'key', CancellationToken())
        self.assertEqual(adapter.reconcile(session).retry_after, 300)
        for _ in range(10): self.assertEqual(adapter.reconcile(session).status, AgentStatus.QUOTA)
        now[0] = 401
        self.assertEqual(adapter.reconcile(session).status, AgentStatus.UNKNOWN)
        with self.assertRaises(ValueError): adapter.continue_session(session, 'repair', 'key2', CancellationToken())
        self.assertEqual(len(self.calls), 1)
        self.assertNotIn('synthetic-fixture', adapter.store.latest(session)['evidence_json'])

    def test_official_retry_hint_is_preserved_without_early_recheck(self):
        now = [100.]
        store = ProviderStore(self.db, clock=lambda: now[0])
        session = store.open('fixture-provider', 'fixture-version', self.profile)
        store.begin(session, 'key', 'prompt')
        store.update('key', 'quota', retry_after=600, evidence={'retry_source': 'fixture_retry_after'})
        reopened = ProviderStore(Database(self.db.path), clock=lambda: now[0])
        self.assertEqual(reopened.cooldown(session), 600)
        now[0] = 699
        self.assertEqual(reopened.cooldown(session), 1)
        for delay in [-1, float('nan'), float('inf'), 86401]:
            with self.assertRaises(ValueError): store.update('key', 'quota', retry_after=delay)

    def test_out_of_scope_or_malformed_proposals_write_nothing(self):
        for data in [{'files': [{'path': 'notes.txt', 'content': 'bad'}]},
                     {'files': [{'path': '../app.py', 'content': 'bad'}]},
                     {'files': [{'path': 'app.py', 'content': 'password=fixture'}]},
                     {'files': []}, {'files': [{'path': 'app.py', 'content': GOOD}] * 2},
                     {'files': [{'path': 'app.py', 'content': GOOD}], 'extra': True}]:
            with self.subTest(data=data), self.assertRaises(ValueError):
                CodexAdapter._validate(json.dumps(data), self.profile)
        self.assertIn('return a - b', (self.repo / 'app.py').read_text())

    def test_secret_source_and_prompt_never_reach_provider(self):
        adapter = self.adapter()
        session = adapter.open_session(self.profile)
        with self.assertRaises(ValueError): adapter.submit(session, 'password=fixture', 'key', CancellationToken())
        (self.repo / 'app.py').write_text('api_key=synthetic-fixture')
        with self.assertRaises(ValueError): adapter.submit(session, 'repair', 'key', CancellationToken())
        self.assertEqual(self.calls, [])

    def test_live_patch_cannot_execute_import_shell_or_file_operations_in_tests(self):
        unsafe = ['import os\ndef add(a, b):\n return os.system("fixture")',
                  'def add(a, b):\n return __import__("os").system("fixture")',
                  '@evil\ndef add(a,b):\n return a+b',
                  'def add(a=evil(),b=0):\n return a+b',
                  'def add(a,b):\n return open("private").read()',
                  'print("top-level code")\ndef add(a,b):\n return a+b']
        for source in unsafe:
            with self.subTest(source=source), self.assertRaises(ValueError):
                CodexAdapter._validate(json.dumps({'files': [{'path': 'app.py', 'content': source}]}), self.profile)
        self.assertEqual(CodexAdapter._validate(json.dumps({'files': [{'path': 'app.py', 'content': GOOD}]}), self.profile),
                         {'app.py': GOOD.encode()})

    def test_owner_change_during_provider_is_preserved(self):
        def changing(*args):
            result = self.runner(*args)
            (self.repo / 'app.py').write_text('owner work')
            return result
        adapter = self.adapter(changing)
        session = adapter.open_session(self.profile)
        with self.assertRaises(ValueError): adapter.submit(session, 'repair', 'key', CancellationToken())
        self.assertEqual((self.repo / 'app.py').read_text(), 'owner work')

    def test_cancelled_late_reply_cannot_write(self):
        def late(*args):
            result = self.runner(*args)
            args[3].cancel('stop')
            return result
        adapter = self.adapter(late)
        session = adapter.open_session(self.profile)
        with self.assertRaises(CancelledError): adapter.submit(session, 'repair', 'key', CancellationToken())
        self.assertEqual(adapter.get_status(session).status, AgentStatus.CANCELLED)
        self.assertIn('return a - b', (self.repo / 'app.py').read_text())

    def test_claimed_complete_with_nonzero_exit_never_writes(self):
        def failed(*args):
            self.runner(*args)
            return 1
        adapter = self.adapter(failed)
        session = adapter.open_session(self.profile)
        adapter.submit(session, 'repair', 'key', CancellationToken())
        self.assertEqual(adapter.get_status(session).status, AgentStatus.ERROR)
        self.assertIn('return a - b', (self.repo / 'app.py').read_text())

    def test_unexpected_tool_event_is_blocked(self):
        def tools(*args):
            args[-1]({'type': 'item.started', 'item': {'type': 'command_execution', 'command': 'not executed'}})
            return 0
        adapter = self.adapter(tools)
        session = adapter.open_session(self.profile)
        with self.assertRaises(ValueError): adapter.submit(session, 'repair', 'key', CancellationToken())
        self.assertIn('return a - b', (self.repo / 'app.py').read_text())

    def test_codex_argv_and_environment_keep_security_controls(self):
        adapter = self.adapter()
        session = adapter.open_session(self.profile)
        adapter.submit(session, 'repair', 'key', CancellationToken())
        argv = self.calls[0][0]
        self.assertEqual(argv[argv.index('--sandbox') + 1], 'read-only')
        self.assertIn('approval_policy="never"', argv)
        self.assertIn('--ignore-user-config', argv)
        self.assertNotIn('--dangerously-bypass-approvals-and-sandbox', argv)
        self.assertNotIn(str(self.repo), argv)
        for feature in DISABLED_FEATURES: self.assertIn(feature, argv)
        with patch.dict(os.environ, {'OPENAI_API_KEY': 'fixture', 'CODEX_HOME': 'fixture', 'TOKEN': 'fixture'}):
            self.assertFalse({'OPENAI_API_KEY', 'CODEX_HOME', 'TOKEN'} & cli_environment().keys())

    def test_antigravity_missing_cli_is_honest_manual_fallback(self):
        with patch('asher.agent.antigravity_adapter.shutil.which', return_value=None):
            caps = AntigravityAdapter().probe_capabilities()
        self.assertFalse(caps.submit)
        self.assertIn('not installed', caps.reason)
        controller, _, _ = fixture_controller(self.root, scenario_turns('good'))
        supervisor = controller.registry.project_supervisor
        supervisor.profiles['fixture'] = replace(self.profile, adapter='antigravity')
        supervisor.adapters['antigravity'] = AntigravityAdapter()
        owner = controller.create_owner_session()
        handoff = controller.project_handoff('fixture', 'Repair addition', owner)
        self.assertTrue(handoff['requires_owner_review'])
        self.assertIn('Do not commit', handoff['prompt'])
        self.assertEqual(controller.project_reports(owner), ())
        with self.assertRaises(PermissionError): controller.project_handoff('fixture', 'repair', controller.create_guest_session())

    def test_transport_real_process_is_bounded_and_cancellable(self):
        token = CancellationToken()
        timer = threading.Timer(.1, token.cancel)
        timer.start()
        try:
            with self.assertRaises(CancelledError):
                run_jsonl([sys.executable, '-c', 'import time; time.sleep(10)'], 'fixture', self.root, token, 2, lambda _: None)
        finally:
            timer.cancel()
        for script in ['print("invalid")', 'print("x" * 100000)']:
            with self.assertRaises(ValueError): run_jsonl([sys.executable, '-c', script], '', self.root, CancellationToken(), 2, lambda _: None)
        events = []
        code = run_jsonl([sys.executable, '-c', 'print(\'{"type":"turn.completed"}\')'], '', self.root, CancellationToken(), 2, events.append)
        self.assertEqual(code, 0)
        self.assertEqual(events, [{'type': 'turn.completed'}])

    def test_migration_preserves_old_rows_and_rolls_back(self):
        with self.db.connect() as c:
            c.execute("UPDATE schema_meta SET value='4'")
            c.execute("INSERT INTO app_settings VALUES('fixture','preserve','now')")
        Database(self.db.path)
        with self.db.connect() as c:
            self.assertEqual(c.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()[0], str(SCHEMA_VERSION))
            self.assertEqual(c.execute("SELECT setting_value FROM app_settings WHERE setting_key='fixture'").fetchone()[0], 'preserve')
        with patch('asher.agent.provider_store.PROVIDER_SCHEMA', 'CREATE TABLE partial(id); INVALID;'):
            with self.assertRaises(sqlite3.Error): Database(self.root / 'broken.db')
        with closing(sqlite3.connect(self.root / 'broken.db')) as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM sqlite_master WHERE name='partial'").fetchone()[0], 0)


if __name__ == '__main__':
    unittest.main()
