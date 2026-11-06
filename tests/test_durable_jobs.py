"""Transactional migration, policy and crash-recovery contracts; disposable data only."""
from dataclasses import replace
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import threading
import unittest
from unittest.mock import patch

from asher.agent.jobs import JobBudget, JobStore, JobBlocked
from asher.agent.loop import AgentLoop
from asher.agent.controller import CompanionController
from asher.config import AsherConfig
from asher.core.cancellation import CancelledError
from asher.core.requests import current_request_id
from asher.security.audit import AuditLog
from asher.security.confirmations import ConfirmationStore
from asher.security.policy import PolicyEngine, ToolPolicy
from asher.security.sessions import SessionManager
from asher.storage import Database, SCHEMA_VERSION
from asher.tools.registry import ToolRegistry, ToolDefinition, successful_result
from asher.types import Actor, Role, AuthMethod, RiskLevel, ToolCall, PlanStep, ExecutionPlan, Evidence, ToolResult


class DurableJobTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory(prefix='asher-p06-')
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.database = Database(self.root / 'asher.db')
        self.jobs = JobStore(self.database)
        self.confirmations = ConfirmationStore()
        self.audit = AuditLog(self.root / 'audit.jsonl')
        self.registry = ToolRegistry(policy=PolicyEngine(), confirmations=self.confirmations, audit=self.audit)
        self.session = SessionManager().create(Actor('owner', 'Owner', Role.OWNER), AuthMethod.LOCAL_UI)
        self.count = 0
        def handler(args, context):
            self.count += 1
            return successful_result(context.metadata['call_id'], 'fixture.read', 'ok', (Evidence('read', 'fixture'),))
        self.definition = ToolDefinition('fixture.read', 'Fixture', {'type': 'object', 'properties': {}, 'additionalProperties': False},
            ToolPolicy('public_web', RiskLevel.HARMLESS_LOCAL), 1, handler, lambda a: ('fixture', 'fixture', {}), idempotent=True)
        self.registry.register(self.definition)
        self.plan = ExecutionPlan('Never persist this private goal', (PlanStep(ToolCall('fixture.read'), 'Private step'),))
        self.loop = AgentLoop(self.registry, self.confirmations, self.audit, jobs=self.jobs)
        self.addCleanup(self.loop.cancel)

    def test_migration_reopen_preserves_existing_data_and_wal(self):
        with self.database.connect() as c:
            c.execute("INSERT INTO app_settings VALUES('fixture','preserve','now')")
            c.execute("UPDATE schema_meta SET value='2' WHERE key='schema_version'")
        again = Database(self.database.path)
        with again.connect() as c:
            self.assertEqual(c.execute('PRAGMA journal_mode').fetchone()[0], 'wal')
            self.assertEqual(c.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()[0], str(SCHEMA_VERSION))
            self.assertEqual(c.execute("SELECT setting_value FROM app_settings WHERE setting_key='fixture'").fetchone()[0], 'preserve')

    def test_future_version_is_not_downgraded(self):
        with self.database.connect() as c:
            c.execute("UPDATE schema_meta SET value='99' WHERE key='schema_version'")
        with self.assertRaises(RuntimeError): Database(self.database.path)
        with self.database.connect() as c:
            self.assertEqual(c.execute("SELECT value FROM schema_meta WHERE key='schema_version'").fetchone()[0], '99')

    def test_migration_failure_rolls_back(self):
        other = self.root / 'failed.db'
        with patch('asher.agent.jobs.JOB_SCHEMA', 'CREATE TABLE temporary_migration(id); INVALID SQL;'):
            with self.assertRaises(sqlite3.Error): Database(other)
        with closing(sqlite3.connect(other)) as c:
            self.assertEqual(c.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(), [])

    def test_events_checkpoint_and_step_ack_agree(self):
        self.loop.start(self.plan, self.session, dry_run=False)
        with self.database.connect() as c:
            row = c.execute('SELECT * FROM job_checkpoints').fetchone()
            event = c.execute('SELECT * FROM job_events ORDER BY sequence DESC LIMIT 1').fetchone()
            self.assertEqual(row['sequence'], event['sequence'])
            self.assertEqual(row['status'], event['status'])
            self.assertEqual(row['next_index'], 1)
            raw = '\n'.join(c.iterdump())
        self.assertNotIn('Never persist this private goal', raw)
        self.assertNotIn('Private step', raw)
        self.assertEqual(self.count, 1)

    def test_pre_dispatch_journal_failure_sends_nothing(self):
        with patch.object(self.jobs, 'before_step', side_effect=sqlite3.OperationalError('fixture')):
            with self.assertRaises(sqlite3.OperationalError): self.loop.start(self.plan, self.session, dry_run=False)
        self.assertEqual(self.count, 0)

    def test_unknown_non_idempotent_resume_is_blocked(self):
        def uncertain(args, context):
            self.count += 1
            return ToolResult(context.metadata['call_id'], 'fixture.send', False, 'paused', 'Unknown completion')
        self.registry.register(replace(self.definition, name='fixture.send', handler=uncertain, idempotent=False))
        plan = replace(self.plan, steps=(PlanStep(ToolCall('fixture.send'), 'Send'),))
        self.loop.start(plan, self.session, dry_run=False)
        self.loop.resume_paused(self.session)
        self.assertEqual(self.count, 1)
        self.assertTrue(self.loop.active.paused)

    def test_single_execution_claim_across_stores(self):
        self.jobs.create(self.plan, self.session, self.registry, False, JobBudget())
        second = JobStore(Database(self.database.path))
        with self.assertRaises(JobBlocked): second.create(replace(self.plan, plan_id='second'), self.session, self.registry, False, JobBudget())
        self.assertEqual(second.list_jobs('owner')[0]['status'], 'running')
        self.jobs.set_status(self.plan.plan_id, 'cancelled')

    def test_transaction_rollback_does_not_publish_partial_job(self):
        with patch.object(self.jobs, '_event', side_effect=RuntimeError('fault')):
            with self.assertRaises(RuntimeError): self.jobs.create(self.plan, self.session, self.registry, False, JobBudget())
        self.assertEqual(self.jobs.list_jobs('owner'), ())

    def test_declined_policy_never_runs_handler(self):
        self.registry.register(replace(self.definition, name='fixture.private', policy=ToolPolicy('files', RiskLevel.SENSITIVE)))
        plan = replace(self.plan, steps=(PlanStep(ToolCall('fixture.private'), 'Private'),))
        result = self.loop.start(plan, self.session, dry_run=False)
        self.assertEqual(result[-1].status, 'awaiting_strong_auth')
        self.assertEqual(self.jobs.list_jobs('owner')[0]['status'], 'waiting_owner')
        self.assertEqual(self.count, 0)

    def test_step_and_attempt_budgets_prevent_dispatch(self):
        self.loop.budget = JobBudget(max_steps=1, max_attempts=1)
        long_plan = replace(self.plan, steps=self.plan.steps + (PlanStep(ToolCall('fixture.read'), 'Again'),))
        self.assertEqual(self.loop.start(long_plan, self.session)[0].status, 'denied')
        self.assertEqual(self.count, 0)

    def test_deadline_stops_waiting_operation(self):
        entered = threading.Event()
        def slow(args, context):
            entered.set()
            context.cancellation.wait(2)
            context.cancellation.raise_if_cancelled()
        self.registry.register(replace(self.definition, name='fixture.slow', handler=slow))
        self.loop.budget = JobBudget(wall_seconds=.05)
        plan = replace(self.plan, steps=(PlanStep(ToolCall('fixture.slow'), 'Wait'),))
        updates = self.loop.start(plan, self.session, dry_run=False)
        self.assertEqual(updates[-1].status, 'cancelled')
        self.assertEqual(self.jobs.list_jobs('owner')[0]['status'], 'cancelled')

    def test_subscriptions_see_committed_status_and_can_unsubscribe(self):
        observed = []
        unsubscribe = self.jobs.subscribe(lambda _: observed.append(self.jobs.list_jobs('owner')[0]['status']))
        self.loop.start(self.plan, self.session)
        self.assertEqual(observed[-1], 'dry_run')
        unsubscribe()

    def test_recovery_rejects_actor_or_argument_change(self):
        self.jobs.create(self.plan, self.session, self.registry, False, JobBudget())
        with self.database.connect() as c: c.execute("UPDATE jobs SET status='ready_to_resume'")
        wrong = replace(self.session, actor=Actor('other', 'Other', Role.OWNER))
        with self.assertRaises(JobBlocked): self.jobs.claim(self.plan.plan_id, self.plan, wrong, self.registry)
        changed = replace(self.plan, steps=(replace(self.plan.steps[0], call=replace(self.plan.steps[0].call, arguments={'secret': 'synthetic'})),))
        with self.assertRaises(JobBlocked): self.jobs.claim(self.plan.plan_id, changed, self.session, self.registry)

    def test_completed_plan_cannot_be_submitted_twice(self):
        self.loop.start(self.plan, self.session, dry_run=False)
        self.assertEqual(self.loop.start(self.plan, self.session, dry_run=False)[0].status, 'denied')
        self.assertEqual(self.count, 1)

    def test_concurrent_create_has_exactly_one_winner(self):
        barrier = threading.Barrier(2)
        results = []
        stores = [JobStore(Database(self.database.path)) for _ in range(2)]
        def create(index):
            barrier.wait()
            try:
                stores[index].create(replace(self.plan, plan_id=str(index)), self.session, self.registry, False, JobBudget())
                results.append('created')
            except JobBlocked:
                results.append('blocked')
        threads = [threading.Thread(target=create, args=(i,)) for i in range(2)]
        for thread in threads: thread.start()
        for thread in threads: thread.join(5)
        self.assertEqual(sorted(results), ['blocked', 'created'])

    def test_attempt_budget_survives_retry(self):
        def retryable(args, context):
            self.count += 1
            return ToolResult(context.metadata['call_id'], 'fixture.retry', False, 'failed', 'Transient fixture', retryable=True)
        self.registry.register(replace(self.definition, name='fixture.retry', handler=retryable))
        self.loop.budget = JobBudget(max_attempts=1)
        plan = replace(self.plan, steps=(PlanStep(ToolCall('fixture.retry'), 'Retry'),))
        updates = self.loop.start(plan, self.session, dry_run=False)
        self.assertEqual(self.count, 1)
        self.assertEqual(updates[-1].status, 'paused')

    def test_pause_at_boundary_then_resume_never_repeats_completed_step(self):
        entered, release = threading.Event(), threading.Event()
        def slow(args, context):
            self.count += 1
            entered.set()
            release.wait(2)
            return successful_result(context.metadata['call_id'], 'fixture.slow', 'ok', (Evidence('read', 'fixture'),))
        self.registry.register(replace(self.definition, name='fixture.slow', handler=slow))
        plan = replace(self.plan, steps=(PlanStep(ToolCall('fixture.slow'), 'Slow'), self.plan.steps[0]))
        thread = threading.Thread(target=lambda: self.loop.start(plan, self.session, dry_run=False))
        thread.start()
        self.assertTrue(entered.wait(1))
        self.loop.pause()
        release.set()
        thread.join(3)
        self.assertFalse(thread.is_alive())
        self.assertEqual(self.count, 1)
        self.assertEqual(self.jobs.list_jobs('owner')[0]['status'], 'paused')
        self.loop.resume_paused(self.session)
        self.assertEqual(self.count, 2)

    def test_ack_failure_leaves_dispatch_uncertain_without_replay(self):
        with patch.object(self.jobs, 'acknowledge', side_effect=sqlite3.OperationalError('fixture')):
            with self.assertRaises(sqlite3.OperationalError): self.loop.start(self.plan, self.session, dry_run=False)
        self.assertEqual(self.count, 1)
        self.assertEqual(self.jobs.list_jobs('owner')[0]['steps'][0]['status'], 'dispatching')

    def test_saved_history_is_actor_scoped(self):
        self.loop.start(self.plan, self.session)
        self.assertEqual(len(self.jobs.list_jobs('owner')), 1)
        self.assertEqual(self.jobs.list_jobs('other'), ())

    def test_controller_recovery_reserves_request_and_propagates_stop(self):
        controller = CompanionController(AsherConfig.load(self.root / 'controller'))
        session = controller.create_owner_session()
        observed = []
        def stopped(args, context):
            observed.append((controller._requests.busy, current_request_id()))
            controller._requests.cancel()
            context.cancellation.raise_if_cancelled()
        controller.registry.register(replace(self.definition, handler=stopped))
        with patch.object(controller.jobs, 'fault', side_effect=RuntimeError('crash after create')):
            with self.assertRaises(RuntimeError): controller.loop.start(self.plan, session)
        saved_plan = replace(self.plan, request_id=controller.jobs.list_jobs(session.actor.user_id)[0]['request_id'])
        # Model a process crash before dispatch; no external effect has happened.
        with controller.database.transaction() as c:
            c.execute("UPDATE jobs SET status='ready_to_resume',next_index=0,dry_run=0")
            c.execute("UPDATE job_steps SET status='pending',attempts=0")
        with self.assertRaises(CancelledError): controller.recover_job(saved_plan, session)
        self.assertEqual(observed, [(True, saved_plan.request_id)])
        self.assertFalse(controller._requests.busy)
        self.assertIsNone(controller.loop.active)
        self.assertEqual(controller.jobs.list_jobs(session.actor.user_id)[0]['status'], 'cancelled')

    def test_recovery_strips_old_confirmation_and_checks_policy_again(self):
        self.registry.register(replace(self.definition, name='fixture.private', idempotent=False,
                                       policy=ToolPolicy('files', RiskLevel.SENSITIVE)))
        plan = replace(self.plan, steps=(PlanStep(ToolCall('fixture.private'), 'Private'),))
        self.loop.start(plan, self.session, dry_run=False)
        saved_plan = self.loop.active.plan
        confirmation = self.loop.active.waiting_confirmation_id
        self.assertTrue(confirmation)
        # The restart fixture loses its in-memory session/approval objects.
        self.loop.cancel()
        with self.database.transaction() as c: c.execute("UPDATE jobs SET status='ready_to_resume'")
        fresh = SessionManager().create(self.session.actor, AuthMethod.LOCAL_UI)
        updates = self.loop.recover(saved_plan, fresh)
        self.assertEqual(updates[-1].status, 'awaiting_strong_auth')
        self.assertNotEqual(self.loop.active.waiting_confirmation_id, confirmation)
        self.assertEqual(self.count, 0)

    def test_fake_clock_recovery_cannot_extend_original_deadline(self):
        self.jobs.clock = lambda: 100
        with patch.object(self.jobs, 'fault', side_effect=RuntimeError('crash after create')):
            with self.assertRaises(RuntimeError): self.loop.start(self.plan, self.session)
        plan = replace(self.plan, request_id=self.jobs.list_jobs('owner')[0]['request_id'])
        with self.database.transaction() as c: c.execute("UPDATE jobs SET status='ready_to_resume'")
        self.jobs.clock = lambda: 401
        result = self.loop.recover(plan, self.session)[-1]
        self.assertEqual(result.status, 'denied')
        self.assertIn('deadline expired', result.message)
        self.assertEqual(self.count, 0)

    def test_emergency_stop_persists_cancelled_and_rejects_recovery(self):
        self.jobs.create(self.plan, self.session, self.registry, False, JobBudget())
        self.jobs.set_status(self.plan.plan_id, 'cancelled')
        self.loop.trigger_emergency_stop()
        self.assertEqual(self.loop.recover(self.plan, self.session)[0].status, 'denied')


if __name__ == '__main__':
    unittest.main()
