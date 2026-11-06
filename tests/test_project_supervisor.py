"""Independent real Git/subprocess checks with deterministic mock agent ports."""
from dataclasses import replace
import json
import os
from pathlib import Path
import sqlite3
import subprocess
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

from asher.agent.mock_coding import ReplayTurn
from asher.agent.project_contracts import AgentStatus, AgentEvent, TestCommand, relative_path
from asher.agent.project_git import bounded_command
from asher.agent.project_store import ProjectStore
from asher.core.cancellation import CancellationToken, CancelledError
from asher.security.strong_auth import DenyStrongAuthenticator
from asher.storage import Database, SCHEMA_VERSION
from asher.testing.project_fixture import (seed_repository, fixture_controller, fixture_plan,
    execute_fixture, scenario_turns, GOOD, BAD)
from asher.types import ActionOutcome


class ProjectSupervisorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='asher-p07-')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.repo = seed_repository(self.root / 'repo')
        self.controllers = []
        self.addCleanup(lambda: [c.loop.cancel() for c in self.controllers])

    def make(self, scenario='good', *, turns=None, retries=0, wall_seconds=20):
        controller, adapter, profile = fixture_controller(self.root, turns or scenario_turns(scenario), retries=retries, wall_seconds=wall_seconds)
        self.controllers.append(controller)
        return controller, adapter, profile

    def test_good_patch_verified_by_real_git_and_tests_and_report_reopens(self):
        controller, adapter, profile = self.make()
        reply, session = execute_fixture(controller)
        self.assertEqual(reply.outcome, ActionOutcome.VERIFIED)
        self.assertEqual(adapter.submissions, 1)
        report = controller.project_reports(session)[0]
        self.assertEqual(report['status'], 'verified')
        self.assertEqual(report['report']['tests'][0]['test_count'], 1)
        self.assertEqual(report['report']['paths'], ['app.py'])
        reopened = ProjectStore(Database(controller.database.path)).reports(session.actor.user_id)
        self.assertEqual(reopened, controller.project_reports(session))
        head = subprocess.check_output(['git', '-C', str(self.repo), 'rev-parse', 'HEAD']).decode().strip()
        self.assertEqual(report['baseline'], head)

    def test_bad_patch_fails_independent_test_even_when_agent_says_complete(self):
        controller, adapter, _ = self.make('bad')
        reply, session = execute_fixture(controller)
        self.assertEqual(reply.outcome, ActionOutcome.FAILED)
        self.assertEqual(adapter.submissions, 1)
        self.assertNotEqual(controller.project_reports(session)[0]['report']['tests'][0]['exit_code'], 0)

    def test_out_of_scope_change_blocks_tests_and_followups(self):
        controller, adapter, _ = self.make('scope', retries=2)
        with patch('asher.agent.project_git.GitInspector.verify_tests', side_effect=AssertionError('Must not run tests')):
            reply, session = execute_fixture(controller)
        self.assertEqual(reply.outcome, ActionOutcome.FAILED)
        self.assertIn('scope', reply.text)
        self.assertEqual(adapter.submissions, 1)
        self.assertIn('Out-of-scope', (self.repo / 'notes.txt').read_text())
        self.assertEqual(controller.project_reports(session)[0]['report']['observed_paths'], ['notes.txt'])

    def test_quota_pauses_and_generic_resume_never_resubmits(self):
        controller, adapter, _ = self.make('quota')
        reply, session = execute_fixture(controller)
        self.assertEqual(reply.outcome, ActionOutcome.PAUSED)
        controller.resume_paused(session)
        self.assertEqual(adapter.submissions, 1)
        self.assertEqual(controller.project_reports(session)[0]['report']['status'], 'quota')

    def test_quota_still_checks_file_scope(self):
        controller, adapter, _ = self.make(turns=(ReplayTurn((('notes.txt', 'bad'),), (AgentStatus.QUOTA,)),))
        reply, _ = execute_fixture(controller)
        self.assertEqual(reply.outcome, ActionOutcome.FAILED)

    def test_evidence_based_followup_can_repair_patch(self):
        controller, adapter, _ = self.make('repair', retries=1)
        with patch.object(adapter, 'continue_session', wraps=adapter.continue_session) as continued:
            reply, session = execute_fixture(controller)
        prompt = continued.call_args.args[1]
        self.assertIn('output_sha256', prompt)
        self.assertNotIn('Traceback', prompt)
        self.assertIn('app.py', prompt)
        self.assertEqual(reply.outcome, ActionOutcome.VERIFIED)
        self.assertEqual(adapter.submissions, 2)
        with controller.database.connect() as c:
            self.assertEqual(c.execute("SELECT COUNT(*) FROM project_events WHERE status='checked'").fetchone()[0], 2)
            self.assertEqual(c.execute("SELECT COUNT(DISTINCT evidence_json) FROM project_events WHERE status='submission_intent'").fetchone()[0], 2)

    def test_retries_are_capped_at_two(self):
        controller, adapter, profile = self.make(turns=scenario_turns('bad') * 4, retries=2)
        reply, _ = execute_fixture(controller)
        self.assertEqual(reply.outcome, ActionOutcome.FAILED)
        self.assertEqual(adapter.submissions, 3)
        with self.assertRaises(ValueError): replace(profile, max_retries=3)

    def test_no_change_is_partial_not_verified(self):
        controller, _, _ = self.make(turns=(ReplayTurn(),))
        reply, _ = execute_fixture(controller)
        self.assertEqual(reply.outcome, ActionOutcome.DISPATCHED_UNVERIFIED)

    def test_existing_dirty_work_is_preserved_without_submission(self):
        controller, adapter, _ = self.make()
        before = 'Owner work stays here\n'
        (self.repo / 'notes.txt').write_text(before)
        reply, _ = execute_fixture(controller)
        self.assertEqual(reply.outcome, ActionOutcome.FAILED)
        self.assertEqual(adapter.submissions, 0)
        self.assertEqual((self.repo / 'notes.txt').read_text(), before)

    def test_dry_run_does_not_submit_test_or_write_project_journal(self):
        controller, adapter, _ = self.make()
        session = controller.create_owner_session()
        pending = controller.loop.start(fixture_plan(), session, dry_run=True)[-1]
        with patch('asher.agent.project_git.GitInspector.verify_tests', side_effect=AssertionError('No tests in dry-run')):
            reply = controller.approve(pending.confirmation_id, session, device_authenticated=True)
        self.assertEqual(reply.outcome, ActionOutcome.DRY_RUN)
        self.assertEqual(adapter.submissions, 0)
        self.assertEqual(controller.project_reports(session), ())

    def test_guest_and_failed_strong_auth_never_dispatch(self):
        controller, adapter, _ = self.make()
        reply = controller.loop.start(fixture_plan(), controller.create_guest_session(), dry_run=False)
        self.assertEqual(reply[-1].outcome, ActionOutcome.FAILED)
        session = controller.create_owner_session()
        pending = controller.loop.start(replace(fixture_plan(), plan_id='owner-fixture-job'), session, dry_run=False)[-1]
        self.assertEqual(pending.status, 'awaiting_strong_auth')
        self.assertTrue(pending.confirmation_id)
        controller.strong_authenticator = DenyStrongAuthenticator()
        denied = controller.approve(pending.confirmation_id, session, device_authenticated=True)
        self.assertEqual(denied.outcome, ActionOutcome.FAILED)
        self.assertEqual(adapter.submissions, 0)

    def test_report_is_actor_scoped(self):
        controller, _, _ = self.make()
        execute_fixture(controller)
        self.assertEqual(ProjectStore(controller.database).reports('unrelated-actor'), ())
        with self.assertRaises(PermissionError): controller.project_reports(controller.create_guest_session())

    def test_test_command_shell_and_python_code_are_rejected(self):
        for argv in [('powershell.exe', '-Command', 'echo unsafe'), ('cmd.exe', '/c', 'whoami'),
                     (os.sys.executable, '-c', 'print(1)'), (os.sys.executable, '-m', 'pip', 'install', 'x')]:
            with self.subTest(argv=argv), self.assertRaises(ValueError): TestCommand(argv)

    def test_traversal_ads_and_device_paths_rejected(self):
        for name in ('../outside.py', '/outside.py', 'C:/outside.py', 'app.py:stream', 'CON', 'tests/../app.py', 'app.py ', 'a\\b'):
            with self.subTest(name=name), self.assertRaises(ValueError): relative_path(name)

    def test_protected_tests_and_git_configuration_cannot_be_allowed(self):
        _, _, profile = self.make()
        for name in ('tests/test_app.py', '.git/config', '.env', '.gitattributes'):
            with self.subTest(name=name), self.assertRaises(ValueError): replace(profile, allowed_files=(name,))

    def test_profile_hardlink_escape_is_rejected(self):
        _, _, profile = self.make()
        outside = self.root / 'outside.py'
        outside.write_text('owner data')
        os.link(outside, self.repo / 'linked.py')
        with self.assertRaises(ValueError): replace(profile, allowed_files=('linked.py',))
        self.assertEqual(outside.read_text(), 'owner data')

    def test_branch_change_denied(self):
        controller, adapter, _ = self.make()
        subprocess.run(['git', '-C', str(self.repo), 'checkout', '-b', 'other'], check=True, capture_output=True)
        reply, _ = execute_fixture(controller)
        self.assertEqual(reply.outcome, ActionOutcome.FAILED)
        self.assertEqual(adapter.submissions, 0)

    def test_changed_test_file_is_caught_before_execution(self):
        controller, adapter, _ = self.make(turns=(ReplayTurn((('tests/test_app.py', 'print("fake")'),)),))
        reply, _ = execute_fixture(controller)
        self.assertEqual(reply.outcome, ActionOutcome.FAILED)
        self.assertIn('scope', reply.text)

    def test_oversize_patch_fails_budget(self):
        controller, _, profile = self.make(turns=(ReplayTurn((('app.py', '#' * 1000),)),))
        controller.registry.project_supervisor.profiles['fixture'] = replace(profile, max_changed_bytes=128)
        reply, _ = execute_fixture(controller)
        self.assertEqual(reply.outcome, ActionOutcome.FAILED)

    def test_stale_events_fail_closed(self):
        controller, adapter, _ = self.make()
        with patch.object(adapter, 'get_status', return_value=AgentEvent(AgentStatus.RUNNING, 1)):
            reply, _ = execute_fixture(controller)
        self.assertEqual(reply.outcome, ActionOutcome.FAILED)
        self.assertIn('Stale', reply.text)

    def test_cancellation_stops_mock_before_next_event(self):
        controller, adapter, _ = self.make()
        finished = threading.Event()
        definition = controller.registry.get('project.supervise')
        def settled(args, context):
            try:
                return definition.handler(args, context)
            finally:
                finished.set()
        original = adapter.get_status
        def cancel(session):
            controller.stop_current_task()
            return original(session)
        with patch.dict(controller.registry._tools, {'project.supervise': replace(definition, handler=settled)}), \
                patch.object(adapter, 'get_status', side_effect=cancel):
            with self.assertRaises(CancelledError): execute_fixture(controller)
            self.assertTrue(finished.wait(2), 'Cancelled supervisor worker did not settle within its bound')
        self.assertTrue(next(iter(adapter.sessions.values()))['cancelled'])
        self.assertEqual(adapter.submissions, 1)
        row = controller.registry.project_supervisor.store.get('fixture-project-call', controller.owner.user_id)
        self.assertEqual(row['status'], 'cancelled')

    def test_raw_prompt_and_test_output_are_not_persisted(self):
        controller, _, _ = self.make('bad')
        _, session = execute_fixture(controller)
        with controller.database.connect() as c:
            rows = c.execute('SELECT prompt_hash,report_json FROM project_runs').fetchall()
            raw = json.dumps([tuple(r) for r in rows])
        self.assertNotIn('Make add return', raw)
        self.assertNotIn('AssertionError', raw)
        self.assertIn('output_sha256', raw)

    def test_profile_requires_verification_commands(self):
        _, _, profile = self.make()
        with self.assertRaises(ValueError): replace(profile, test_commands=())

    def test_git_process_filter_is_denied_without_invoking_it(self):
        controller, adapter, _ = self.make()
        subprocess.run(['git', '-C', str(self.repo), 'config', 'filter.fixture.clean', 'exit 17'], check=True)
        reply, _ = execute_fixture(controller)
        self.assertEqual(reply.outcome, ActionOutcome.FAILED)
        self.assertIn('filters are unsupported', reply.text)
        self.assertEqual(adapter.submissions, 0)

    def test_bounded_command_timeout_and_output_cap(self):
        # Fixed fixture commands, never model-selected or registered as tools.
        timed = bounded_command((os.sys.executable, '-c', 'import time; time.sleep(5)'), self.repo, CancellationToken(), .1)
        self.assertEqual(timed.reason, 'deadline')
        large = bounded_command((os.sys.executable, '-c', 'print("x" * 100000)'), self.repo, CancellationToken(), 3, limit=256)
        self.assertEqual(large.reason, 'output_limit')
        self.assertLessEqual(len(large.output), 256)

    def test_test_command_environment_does_not_inherit_provider_credentials(self):
        with patch.dict(os.environ, {'OPENAI_API_KEY': 'synthetic-private-fixture'}):
            result = bounded_command((os.sys.executable, '-c', 'import os; print("OPENAI_API_KEY" in os.environ)'),
                                     self.repo, CancellationToken(), 3)
        self.assertEqual(result.code, 0)
        self.assertEqual(result.output.strip(), b'False')

    def test_empty_test_suite_cannot_be_verified(self):
        controller, _, _ = self.make()
        # This is a baseline fixture with no tests; the agent cannot edit tests.
        (self.repo / 'tests' / 'test_app.py').write_text('# No tests\n')
        subprocess.run(['git', '-C', str(self.repo), 'add', 'tests/test_app.py'], check=True)
        subprocess.run(['git', '-C', str(self.repo), '-c', 'user.name=Fixture', '-c', 'user.email=fixture@local.invalid',
                        '-c', 'commit.gpgsign=false', 'commit', '-m', 'Empty verification fixture'], check=True, capture_output=True)
        reply, _ = execute_fixture(controller)
        self.assertEqual(reply.outcome, ActionOutcome.FAILED)

    def test_mutation_during_tests_invalidates_completion(self):
        controller, _, _ = self.make()
        from asher.agent.project_git import GitInspector
        original = GitInspector.verify_tests
        def changing(inspector):
            result = original(inspector)
            (self.repo / 'app.py').write_text(BAD)
            return result
        with patch.object(GitInspector, 'verify_tests', changing):
            reply, _ = execute_fixture(controller)
        self.assertEqual(reply.outcome, ActionOutcome.FAILED)
        self.assertIn('changed while verification', reply.text)

    def test_live_adapter_capability_cannot_be_enabled_in_mock_phase(self):
        controller, adapter, _ = self.make()
        with patch.object(adapter, 'probe_capabilities', return_value=replace(adapter.probe_capabilities(), live=True)):
            reply, _ = execute_fixture(controller)
        self.assertEqual(reply.outcome, ActionOutcome.FAILED)
        self.assertEqual(adapter.submissions, 0)

    def test_adapter_without_status_or_cancel_is_unsupported(self):
        controller, adapter, _ = self.make()
        with patch.object(adapter, 'probe_capabilities', return_value=replace(adapter.probe_capabilities(), status=False, cancel=False)):
            reply, _ = execute_fixture(controller)
        self.assertEqual(reply.outcome, ActionOutcome.FAILED)
        self.assertEqual(adapter.submissions, 0)

    def test_secret_goal_is_rejected_before_prompt_or_submission(self):
        controller, adapter, _ = self.make()
        plan = fixture_plan()
        step = plan.steps[0]
        step = replace(step, call=replace(step.call, arguments={'profile_id': 'fixture', 'goal': 'password=synthetic-private-fixture'}))
        session = controller.create_owner_session()
        pending = controller.loop.start(replace(plan, steps=(step,)), session, dry_run=False)[-1]
        reply = controller.approve(pending.confirmation_id, session, device_authenticated=True)
        self.assertEqual(reply.outcome, ActionOutcome.FAILED)
        self.assertEqual(adapter.submissions, 0)
        self.assertNotIn('synthetic-private-fixture', controller.config.runtime.audit_log.read_text())

    def test_project_schema_migration_rollback_and_preservation(self):
        controller, _, _ = self.make()
        with controller.database.connect() as c:
            c.execute("UPDATE schema_meta SET value='3'")
        Database(controller.database.path)
        with controller.database.connect() as c:
            self.assertEqual(c.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()[0], str(SCHEMA_VERSION))
        with patch('asher.agent.project_store.PROJECT_SCHEMA', 'CREATE TABLE partial(id); BROKEN;'):
            with self.assertRaises(sqlite3.Error): Database(self.root / 'rollback.db')


if __name__ == '__main__':
    unittest.main()
