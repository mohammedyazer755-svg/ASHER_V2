"""Deterministic outcome contracts; OS/model boundaries are fixtures."""
from __future__ import annotations

from dataclasses import replace
from datetime import timedelta
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from asher.agent.controller import CompanionController
from asher.brain.plans import ProposedPlan, PLAN_JSON_SCHEMA, validate_plan_payload
from asher.config import AsherConfig
from asher.core.cancellation import CancellationToken
from asher.core.state import AssistantState
from asher.security.policy import ToolPolicy
from asher.tools.registry import ToolContext, ToolDefinition, successful_result
from asher.types import (ActionOutcome, AuthMethod, Evidence, EvidenceGrade, ExecutionPlan,
                         PlanStep, RiskLevel, ToolCall, ToolResult, VerificationResult)
from asher.ui.companion_adapter import CompanionDesktopController
from asher.ui.controller import ConversationTurn


POSTCONDITION = "The requested fixture state is observed."
METHOD = "fixture.read_state"


class SilentTTS:
    selected_profile_name = 'asher_male'
    selected_profile = SimpleNamespace(name='asher_male', speed=1., style='', provider='sapi')
    is_speaking = False
    def stop(self): return 0
    def speak_async(self, *args, **kwargs): return None
    def close(self, **kwargs): pass


class ActionOutcomeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix='asher-outcomes-')
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.controller = CompanionController(replace(AsherConfig.load(self.root), dry_run=False))
        self.controller.planner.ollama = self.controller.planner.openai = None
        self.registry = self.controller.registry
        self.loop = self.controller.loop
        self.session = self.controller.create_owner_session()
        self.addCleanup(self.loop.cancel)

    @staticmethod
    def accepted(arguments, context):
        return successful_result(context.metadata['call_id'], context.metadata['tool_name'],
                                 'Dispatch accepted.', (Evidence('api_ack', 'API accepted'),),
                                 dry_run=context.dry_run)

    @staticmethod
    def confirmed(arguments, context, result):
        return VerificationResult(EvidenceGrade.CONFIRMED, POSTCONDITION, METHOD,
                                  (Evidence('state_read', 'Independent fixture observation', source=METHOD),))

    def register(self, name='fixture.action', *, handler=None, verifier=None, idempotent=False,
                 risk=RiskLevel.CONVERSATION, timeout=1.):
        self.registry.register(ToolDefinition(
            name, 'Fixture action', {'type': 'object', 'properties': {}, 'required': [], 'additionalProperties': False},
            ToolPolicy('fixture', risk), timeout, handler or self.accepted,
            lambda args: ('fixture', 'Fixture action', {}), verifier=verifier, idempotent=idempotent,
            expected_postcondition=POSTCONDITION, verification_method=METHOD,
        ))
        return PlanStep(ToolCall(name), 'Fixture action')

    def run_plan(self, *steps, dry_run=False, session=None):
        return self.loop.start(ExecutionPlan('Fixture goal', tuple(steps)), session or self.session, dry_run=dry_run)

    def test_api_ack_is_partial_not_verified_even_if_handler_claims_verification(self):
        def liar(args, context):
            return replace(self.accepted(args, context), verification=self.confirmed(args, context, None))
        updates = self.run_plan(self.register(handler=liar))
        result = updates[0].result
        self.assertTrue(result.success)  # Compatibility: dispatch acceptance only.
        self.assertEqual(result.outcome, ActionOutcome.DISPATCHED_UNVERIFIED)
        self.assertEqual(result.verification.grade, EvidenceGrade.PARTIAL)
        self.assertEqual(updates[-1].outcome, ActionOutcome.DISPATCHED_UNVERIFIED)
        self.assertEqual(self.loop.states.current, AssistantState.DISPATCHED_UNVERIFIED)
        self.assertNotIn('verified results', updates[-1].message)

    def test_defined_observer_confirms_and_binds_request_step_attempt_and_evidence(self):
        step = self.register(verifier=self.confirmed)
        events = []
        self.addCleanup(self.loop.states.subscribe(events.append))
        updates = self.run_plan(step)
        result = updates[0].result
        self.assertEqual(updates[-1].outcome, ActionOutcome.VERIFIED)
        self.assertTrue(result.request_id)
        self.assertEqual(result.request_id, updates[-1].request_id)
        self.assertEqual({event.request_id for event in events}, {result.request_id})
        self.assertEqual(result.verification.request_id, result.request_id)
        self.assertEqual(result.verification.step_id, step.step_id)
        self.assertEqual(result.verification.call_id, step.call.call_id)
        self.assertEqual((result.step_id, result.attempt), (step.step_id, 1))
        encoded = json.loads(json.dumps(result.to_dict()))
        self.assertEqual(encoded['outcome'], 'verified')
        self.assertEqual(encoded['verification']['grade'], 'confirmed')
        self.assertTrue(encoded['verification']['evidence'][0]['evidence_id'])

    def test_confirmed_grade_requires_sourced_observation_and_postcondition(self):
        with self.assertRaises(ValueError):
            VerificationResult(EvidenceGrade.CONFIRMED)
        with self.assertRaises(ValueError):
            VerificationResult(EvidenceGrade.CONFIRMED, POSTCONDITION, METHOD, (Evidence('ack', 'ack'),))

    def test_step_postcondition_cannot_be_satisfied_by_a_different_observation(self):
        step = replace(self.register(verifier=self.confirmed), expected_postcondition='A different requested state.')
        result = self.run_plan(step)[0].result
        self.assertEqual(result.verification.grade, EvidenceGrade.PARTIAL)
        self.assertEqual(result.outcome, ActionOutcome.DISPATCHED_UNVERIFIED)

    def test_observation_contradiction_fails_without_retry(self):
        handler = Mock(side_effect=self.accepted)
        observer = lambda *args: VerificationResult(EvidenceGrade.CONTRADICTED, POSTCONDITION, METHOD,
                                                     summary='Requested state is absent.')
        updates = self.run_plan(self.register(handler=handler, verifier=observer, idempotent=True))
        self.assertEqual(updates[-1].outcome, ActionOutcome.FAILED)
        self.assertEqual(updates[0].result.error_code, 'postcondition_contradicted')
        handler.assert_called_once()

    def test_inaccessible_observer_does_not_repeat_dispatch(self):
        handler = Mock(side_effect=self.accepted)
        updates = self.run_plan(self.register(handler=handler, verifier=Mock(side_effect=OSError('fixture'))))
        self.assertEqual(updates[0].result.verification.grade, EvidenceGrade.INACCESSIBLE)
        self.assertEqual(updates[-1].outcome, ActionOutcome.DISPATCHED_UNVERIFIED)
        handler.assert_called_once()

    def test_dry_run_skips_live_observer_and_does_not_claim_verified_effects(self):
        observer = Mock(side_effect=AssertionError('No live observer in dry run'))
        updates = self.run_plan(self.register(verifier=observer), dry_run=True)
        self.assertEqual(updates[0].result.outcome, ActionOutcome.DRY_RUN)
        self.assertEqual(updates[-1].outcome, ActionOutcome.DRY_RUN)
        observer.assert_not_called()

    def test_non_idempotent_handler_cannot_enable_automatic_retries(self):
        def transient(args, context):
            return ToolResult(context.metadata['call_id'], context.metadata['tool_name'], False,
                              'failed', 'Unknown side effect', retryable=True)
        handler = Mock(side_effect=transient)
        updates = self.run_plan(self.register(handler=handler))
        handler.assert_called_once()
        self.assertFalse(updates[0].result.retryable)
        self.assertEqual(updates[-1].outcome, ActionOutcome.FAILED)

    def test_idempotent_retry_rechecks_policy_and_is_bounded(self):
        def transient(args, context):
            return ToolResult(context.metadata['call_id'], context.metadata['tool_name'], False,
                              'failed', 'Transient read failure', retryable=True)
        handler = Mock(side_effect=transient)
        with patch.object(self.registry.policy, 'evaluate', wraps=self.registry.policy.evaluate) as policy:
            updates = self.run_plan(self.register(handler=handler, idempotent=True))
        self.assertEqual(handler.call_count, 2)
        # Each attempt checks both registry entry and the worker dispatch boundary.
        self.assertEqual(policy.call_count, 4)
        self.assertEqual([u.result.attempt for u in updates if u.status == 'step'], [1, 2])
        self.assertEqual(updates[-1].outcome, ActionOutcome.FAILED)

    def test_unverified_dependency_pauses_before_next_action_and_can_be_cancelled(self):
        first = self.register()
        handler = Mock(side_effect=self.accepted)
        second = replace(self.register('fixture.next', handler=handler), depends_on=(first.step_id,))
        updates = self.run_plan(first, second)
        handler.assert_not_called()
        self.assertEqual(updates[-1].outcome, ActionOutcome.PAUSED)
        self.assertEqual(self.loop.active.request.scope, ('fixture.action', 'fixture.next'))
        self.assertEqual(self.loop.active.request.session_id, self.session.session_id)
        self.assertEqual(self.loop.active.request.cancellation_id, updates[-1].request_id)
        self.assertEqual(self.loop.cancel()[-1].outcome, ActionOutcome.CANCELLED)
        self.assertIsNone(self.loop.active)

    def test_denied_step_stops_mixed_plan_and_preserves_prior_evidence(self):
        first = self.register(verifier=self.confirmed)
        denied = Mock(side_effect=self.accepted)
        second = self.register('fixture.private', handler=denied, risk=RiskLevel.HARMLESS_LOCAL)
        third_handler = Mock(side_effect=self.accepted)
        third = self.register('fixture.third', handler=third_handler)
        updates = self.run_plan(first, second, third, session=self.controller.create_guest_session())
        self.assertEqual(updates[0].result.outcome, ActionOutcome.VERIFIED)
        self.assertEqual(updates[1].result.error_code, 'permission_denied')
        self.assertEqual(updates[-1].outcome, ActionOutcome.FAILED)
        denied.assert_not_called()
        third_handler.assert_not_called()
        self.assertEqual(len({u.request_id for u in updates}), 1)

    def test_expired_confirmation_does_not_dispatch_or_rebind_request(self):
        self.registry.confirmations.ttl = timedelta(seconds=-1)
        handler = Mock(side_effect=self.accepted)
        updates = self.run_plan(self.register(handler=handler, risk=RiskLevel.EXTERNAL_COMMUNICATION))
        self.assertEqual(updates[-1].outcome, ActionOutcome.WAITING_OWNER)
        denied = self.loop.approve_and_resume(updates[-1].confirmation_id, self.session, AuthMethod.LOCAL_UI)
        self.assertEqual(denied[-1].outcome, ActionOutcome.FAILED)
        self.assertEqual(denied[-1].request_id, updates[-1].request_id)
        self.assertEqual(self.loop.active.waiting_confirmation_id, updates[-1].confirmation_id)
        handler.assert_not_called()

    def test_wrong_confirmation_cannot_reject_active_plan(self):
        updates = self.run_plan(self.register(risk=RiskLevel.EXTERNAL_COMMUNICATION))
        denied = self.loop.reject('unrelated', self.session)
        self.assertEqual(denied[-1].outcome, ActionOutcome.FAILED)
        self.assertEqual(self.loop.active.waiting_confirmation_id, updates[-1].confirmation_id)

    def test_real_file_write_verifier_requires_exact_approval_and_reads_back(self):
        path = self.root / 'approved.txt'
        step = PlanStep(ToolCall('files.write_text', {'path': str(path), 'content': 'fixture text'}), 'Write fixture')
        updates = self.run_plan(step)
        pending = updates[-1].confirmation_id
        self.assertFalse(path.exists())
        self.assertEqual(updates[-1].outcome, ActionOutcome.WAITING_OWNER)
        self.assertEqual(self.loop.approve_and_resume(pending, self.session, AuthMethod.VOICE)[-1].outcome,
                         ActionOutcome.FAILED)
        self.assertFalse(path.exists())
        # Device credential here is a deterministic fixture, not Windows Hello proof.
        resumed = self.loop.approve_and_resume(pending, self.session, AuthMethod.DEVICE_CREDENTIAL)
        self.assertEqual(path.read_text(encoding='utf-8'), 'fixture text')
        self.assertEqual(resumed[-1].outcome, ActionOutcome.VERIFIED)
        self.assertEqual(resumed[-1].request_id, updates[-1].request_id)
        result = resumed[0].result
        self.assertEqual(result.verification.method, 'filesystem.read_text')
        self.assertEqual(result.verification.grade, EvidenceGrade.CONFIRMED)

    def test_late_result_cannot_complete_or_clear_a_replacement_plan(self):
        entered, release, finished = threading.Event(), threading.Event(), threading.Event()
        def late(args, context):
            entered.set()
            release.wait(2)
            finished.set()
            return self.accepted(args, context)
        first = self.register(handler=late, verifier=self.confirmed)
        output = []
        worker = threading.Thread(target=lambda: output.extend(self.run_plan(first)))
        worker.start()
        try:
            self.assertTrue(entered.wait(1))
            old_identity = self.loop.active.plan.request_id
            self.loop.cancel()
            second = self.register('fixture.wait', risk=RiskLevel.EXTERNAL_COMMUNICATION)
            pending = self.run_plan(second)[-1]
            worker.join(1)
            self.assertFalse(worker.is_alive())
            release.set()
            self.assertTrue(finished.wait(1))
            self.assertEqual(self.loop.active.plan.request_id, pending.request_id)
            self.assertNotEqual(old_identity, pending.request_id)
            self.assertFalse(any(u.outcome is ActionOutcome.VERIFIED for u in output))
            events = [json.loads(line) for line in self.controller.config.runtime.audit_log.read_text().splitlines()]
            self.assertFalse(any(e.get('event') == 'tool_completed' and e.get('request_id') == old_identity for e in events))
        finally:
            release.set()
            worker.join(2)

    def test_timeout_pauses_non_idempotent_action_for_reconciliation(self):
        release = threading.Event()
        def slow(args, context):
            release.wait(2)
            return self.accepted(args, context)
        try:
            updates = self.run_plan(self.register(handler=slow, timeout=.02))
            self.assertEqual(updates[-1].outcome, ActionOutcome.PAUSED)
            self.assertFalse(updates[0].result.retryable)
            self.assertTrue(self.loop.active.paused)
        finally:
            release.set()

    def test_foreign_result_identity_is_discarded(self):
        def foreign(args, context):
            return replace(self.accepted(args, context), call_id='different-operation')
        updates = self.run_plan(self.register(handler=foreign, verifier=self.confirmed))
        self.assertEqual(updates[0].result.error_code, 'stale_result')
        self.assertEqual(updates[-1].outcome, ActionOutcome.FAILED)

    def test_handler_cancelled_result_remains_cancelled_at_task_level(self):
        def cancelled(args, context):
            return ToolResult(context.metadata['call_id'], context.metadata['tool_name'], False,
                              'cancelled', 'Operation cancelled', error_code='cancelled')
        updates = self.run_plan(self.register(handler=cancelled))
        self.assertEqual(updates[-1].outcome, ActionOutcome.CANCELLED)
        self.assertIsNone(self.loop.active)

    def test_verifier_timeout_is_bounded_and_does_not_redispatch(self):
        entered, release = threading.Event(), threading.Event()
        handler = Mock(side_effect=self.accepted)
        def slow_observer(*args):
            entered.set()
            release.wait(2)
            return self.confirmed(*args)
        try:
            updates = self.run_plan(self.register(handler=handler, verifier=slow_observer, timeout=.05))
            self.assertTrue(entered.is_set())
            self.assertEqual(updates[-1].outcome, ActionOutcome.PAUSED)
            handler.assert_called_once()
        finally:
            release.set()

    def test_window_disappearing_before_independent_observation_is_unverified(self):
        from asher.tools.windows import AppCatalog, AppEntry, AppResolution
        from asher.ui.conversation_home import tool_outcome_label
        process = Mock(pid=42)
        process.poll.return_value = None
        adapter = CompanionDesktopController(self.controller, tts=SilentTTS())
        self.addCleanup(adapter.close)
        with patch.object(AppCatalog, 'resolve', return_value=AppResolution(AppEntry('Calculator', 'fixture', ('calc.exe',)))), \
             patch('asher.tools.windows.subprocess.Popen', return_value=process), \
             patch('asher.tools.windows.visible_windows', side_effect=[[], [(27, 'Calculator')], []]), \
             patch('asher.tools.windows.window_process_id', return_value=42), \
             patch('asher.tools.windows.process_image', return_value='calc.exe'):
            response = adapter.submit_text('open calculator')
        self.assertEqual(response.outcome, 'dispatched_unverified')
        card = next(turn for turn in adapter.conversation() if turn.kind == 'tool')
        self.assertEqual(card.verification_grade, 'not_observed')
        self.assertNotIn('[PID', tool_outcome_label(card))

    def test_desktop_uses_canonical_unverified_and_failed_outcomes(self):
        from asher.ui.conversation_home import tool_outcome_label
        adapter = CompanionDesktopController(self.controller, tts=SilentTTS())
        self.addCleanup(adapter.close)
        step = self.register()
        with patch.object(self.controller.planner, 'plan', return_value=ProposedPlan('fixture', (step,))):
            response = adapter.submit_text('Perform the fixture action')
        self.assertEqual(response.outcome, 'dispatched_unverified')
        self.assertEqual(adapter.status().state, AssistantState.DISPATCHED_UNVERIFIED)
        card = next(turn for turn in adapter.conversation() if turn.kind == 'tool')
        self.assertEqual(card.verification_grade, 'partial')
        self.assertNotIn('\u2714', tool_outcome_label(card))
        legacy = ConversationTurn('Tool', 'claimed', status='verified', evidence=({'kind': 'api_ack'},))
        self.assertNotIn('\u2714', tool_outcome_label(legacy))
        failed = self.register('fixture.fail', handler=lambda args, ctx: ToolResult(
            ctx.metadata['call_id'], ctx.metadata['tool_name'], False, 'failed', 'Fixture failure'))
        with patch.object(self.controller.planner, 'plan', return_value=ProposedPlan('fixture', (failed,))):
            response = adapter.submit_text('Perform the failing fixture')
        self.assertEqual(response.outcome, 'failed')
        self.assertEqual(adapter.status().state, AssistantState.ERROR)

    def test_provider_schema_remains_compatible_and_cannot_supply_verification(self):
        self.register()
        payload = {'goal': 'fixture', 'response': '', 'steps': [
            {'id': 'first', 'tool': 'fixture.action', 'arguments': {}, 'description': 'fixture', 'depends_on': []}]}
        proposed = validate_plan_payload(payload, self.registry, provider='fixture', offline=True)
        self.assertEqual(proposed.steps[0].expected_postcondition, '')
        self.assertNotIn('verification', PLAN_JSON_SCHEMA['properties']['steps']['items']['properties'])
        self.assertEqual(self.run_plan(*proposed.steps)[-1].outcome, ActionOutcome.DISPATCHED_UNVERIFIED)
