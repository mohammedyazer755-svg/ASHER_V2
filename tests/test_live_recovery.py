"""Focused recovery/provider regressions, with no network or real side effects."""
from dataclasses import replace
import json
import os
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from asher.agent.controller import CompanionController
from asher.brain.providers import GroqResponsesProvider, ProviderError
from asher.config import AsherConfig
from asher.core.cancellation import CancellationToken
from asher.core.requests import RequestContext, request_scope
from asher.core.state import AssistantState


class GroqRecoveryTests(unittest.TestCase):
    def test_key_alone_does_not_approve_online_transmission(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {
            'ASHER_CLOUD_PROVIDER': 'groq', 'GROQ_API_KEY': 'synthetic-fixture',
            'ASHER_REASONING_MODE': 'offline_only', 'ASHER_ALLOW_CLOUD_REASONING': 'false',
        }):
            config = AsherConfig.load(temp)
            self.assertTrue(config.cloud_reasoning_configured)
            self.assertFalse(config.allow_cloud_reasoning)

    def test_strict_nonstreaming_groq_plan_stays_on_existing_policy_path(self):
        calls = []
        def create(**kwargs):
            calls.append(kwargs)
            return SimpleNamespace(output_text=json.dumps({'goal':'explain','response':'A bounded answer.','steps':[]}))
        provider = GroqResponsesProvider(client=SimpleNamespace(responses=SimpleNamespace(create=create)))
        with tempfile.TemporaryDirectory() as temp:
            controller = CompanionController(AsherConfig.load(temp))
            try:
                with request_scope(RequestContext('groq-fixture', CancellationToken())):
                    reply = provider.plan('Explain recursion', context={'local_memory':'private fixture'},
                        tool_schemas=[], registry=controller.registry, on_token=lambda _: None)
                self.assertEqual(reply.provider, 'groq_responses')
                self.assertEqual(calls[0]['model'], 'openai/gpt-oss-20b')
                self.assertNotIn('stream', calls[0])
                self.assertFalse(calls[0]['store'])
                self.assertTrue(calls[0]['text']['format']['strict'])
                self.assertEqual(calls[0]['reasoning']['effort'], 'low')
                self.assertEqual(calls[0]['max_output_tokens'], 2048)
                arguments = calls[0]['text']['format']['schema']['properties']['steps']['items']['properties']['arguments']
                self.assertFalse(arguments['additionalProperties'])
                self.assertEqual(arguments['properties'], {})
                self.assertNotIn('required', arguments)
                self.assertNotIn('private fixture', calls[0]['input'])
                self.assertFalse(reply.steps)
            finally:
                controller.close()

    def test_unknown_provider_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp, patch.dict(os.environ, {'ASHER_CLOUD_PROVIDER':'unknown'}):
            with self.assertRaises(ValueError):
                AsherConfig.load(temp)

    def test_groq_empty_arguments_remain_closed_without_vacuous_required(self):
        schema = {'type':'object','properties':{'args':{
            'type':'object','properties':{},'required':[], 'additionalProperties':False}},
            'required':['args'],'additionalProperties':False}
        result = GroqResponsesProvider._prepare_schema(schema)
        self.assertEqual(result['required'], ['args'])
        self.assertNotIn('required',result['properties']['args'])
        self.assertFalse(result['properties']['args']['additionalProperties'])

    def test_clock_returns_observed_time_with_readback_evidence(self):
        with tempfile.TemporaryDirectory() as temp:
            controller = CompanionController(replace(AsherConfig.load(temp), dry_run=False))
            try:
                reply = controller.handle_text('what time is it', controller.create_owner_session())
                self.assertIn('It is ', reply.text)
                self.assertEqual(reply.outcome.value, 'verified')
                self.assertTrue(any(item.result and item.result.verification and any(e.kind == 'clock_readback' for e in item.result.verification.evidence)
                                    for item in reply.updates))
            finally:
                controller.close()

    def test_clock_does_not_hide_a_later_denied_step(self):
        from asher.brain.plans import ProposedPlan
        from asher.types import PlanStep, ToolCall
        with tempfile.TemporaryDirectory() as temp:
            controller = CompanionController(replace(AsherConfig.load(temp), dry_run=False))
            try:
                plan = ProposedPlan('clock then forbidden tool', steps=(
                    PlanStep(ToolCall('system.local_time', {}), 'Read clock', step_id='clock'),
                    PlanStep(ToolCall('forbidden.fixture', {}), 'Denied fixture', step_id='denied'),
                ))
                with patch.object(controller.planner, 'plan', return_value=plan):
                    reply = controller.handle_text('clock then forbidden fixture', controller.create_owner_session())
                self.assertNotEqual(reply.outcome.value, 'verified')
                self.assertFalse(reply.text.startswith('It is '))
            finally:
                controller.close()


class LiveUiRecoveryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
        from PySide6.QtWidgets import QApplication
        cls.app = QApplication.instance() or QApplication([])

    def test_hud_submit_uses_window_controller_dispatch_and_reports_failures(self):
        from tests.test_ui import _controller
        from asher.ui.window import AsherMainWindow
        from asher.ui.controller import LiveStep
        window = AsherMainWindow(_controller())
        try:
            self.assertEqual(window.companion_mode.orb.hud_bridge._action_handlers['submit_text'], window.submit_text_from)
            events=[]
            window.companion_mode.orb.hud_bridge.activeTaskUpdated.connect(lambda value:events.append(json.loads(value)))
            window.controller.live_steps=lambda:(LiveStep('bad','Denied action','failed'),)
            window.companion_mode.refresh_status(window.controller.status())
            self.assertEqual(events[-1]['title'],'Task failed')
        finally:
            window.close()

    def test_unprobed_models_are_not_claimed_connected(self):
        from tests.test_ui import _controller
        from asher.ui.window import AsherMainWindow
        window = AsherMainWindow(_controller())
        try:
            events=[]
            window.companion_mode.orb.hud_bridge.systemCoreUpdated.connect(lambda value:events.append(json.loads(value)))
            status=replace(window.controller.status(),offline=False,api_configured=True,
                           cloud_provider_configured=True,reasoning_mode='cloud_first')
            window.companion_mode.refresh_status(status)
            self.assertEqual(events[-1]['local_engine'],'Not checked')
            self.assertEqual(events[-1]['cloud_engine'],'Configured (Online allowed)')
        finally:
            window.close()

if __name__ == '__main__':
    unittest.main()
