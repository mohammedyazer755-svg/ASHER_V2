"""Focused recovery/provider regressions, with no network or real side effects."""
from dataclasses import replace
import json
import os
from pathlib import Path
import tempfile
from itertools import count
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from asher.agent.controller import CompanionController
from asher.brain.providers import GroqResponsesProvider, GeminiProvider, ProviderError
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


class LiveCommandTests(unittest.TestCase):
    def test_first_use_message_keeps_literal_recipient_for_exact_ui_verification(self):
        from asher.brain.deterministic import DeterministicPlanner, ContactResolver
        planner = DeterministicPlanner(ContactResolver())
        plan = planner.plan('send a WhatsApp message to Demo Contact saying Hello and open Calculator')
        self.assertEqual([s.call.tool_name for s in plan.steps], ['whatsapp.prepare','whatsapp.send'])
        self.assertEqual(plan.steps[-1].call.arguments, {'contact':'Demo Contact','message':'Hello and open Calculator'})
        self.assertFalse(planner.plan('send hello to her').steps)
        known = DeterministicPlanner(ContactResolver(('Different Person',)))
        self.assertFalse(known.plan('send hello to Demo Contact').steps)

    def test_compound_project_request_has_a_project_postcondition(self):
        from asher.brain.deterministic import DeterministicPlanner
        planner = DeterministicPlanner()
        plan = planner.plan('open Antigravity and open this project')
        self.assertEqual(plan.steps[0].call.tool_name, 'app.open_project')
        self.assertEqual(plan.steps[0].call.arguments['project'], 'this project')
        reverse = planner.plan('open the VOICE AI project in Antigravity')
        self.assertEqual(reverse.steps[0].call.arguments['project'], 'VOICE AI')
        self.assertIsNone(planner.plan('open Antigravity and perform an unspecified task'))

    def test_project_root_boundary_and_exact_window_name(self):
        from asher.tools.windows import AppCatalog, WindowsAppTools
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / 'VOICE AI'
            root.mkdir()
            tools = WindowsAppTools(AppCatalog(), project_roots=(root,))
            self.assertEqual(tools._project_path('this project'), root.resolve())
            with self.assertRaises(ValueError):
                tools._project_path(temp)
            (root / '.git').mkdir()
            with self.assertRaises(ValueError):
                tools._project_path(str(root / '.git'))
            exe = Path(temp) / 'Antigravity.exe'
            with patch('asher.tools.windows.visible_windows', return_value=[
                    (1, 'VOICE AI-P13 - Antigravity'), (2, 'VOICE AI - Antigravity')]), \
                 patch('asher.tools.windows.window_process_id', return_value=23), \
                 patch('asher.tools.windows.process_image', return_value=str(exe)):
                self.assertEqual(tools._project_windows('Antigravity',root,exe), [(2,23)])

    def test_project_dispatch_without_observed_project_stays_unverified(self):
        from asher.tools.windows import AppCatalog, WindowsAppTools
        from asher.tools.registry import ToolContext
        from asher.types import EvidenceGrade, ToolCall
        with tempfile.TemporaryDirectory() as temp:
            controller = CompanionController(replace(AsherConfig.load(temp), dry_run=False))
            try:
                tools = WindowsAppTools(AppCatalog(), project_roots=(temp,))
                for definition in tools.definitions():
                    if definition.name == 'app.open_project':
                        controller.registry._tools[definition.name] = definition
                token = CancellationToken()
                context = ToolContext(controller.create_owner_session(), token, False)
                with patch.object(tools,'_editor_executable',return_value=Path(temp)/'Antigravity.exe'), \
                     patch.object(tools,'_project_windows',return_value=[]), \
                     patch('asher.tools.windows.subprocess.Popen') as launch, \
                     patch('asher.tools.windows.time.monotonic', side_effect=count(0.,10.)):
                    result = tools.open_project({'app_name':'Antigravity','project':temp},
                        replace(context, metadata={'call_id':'fixture','tool_name':'app.open_project'}))
                    verification = tools.verify_project({'app_name':'Antigravity','project':temp},context,result)
                launch.assert_called_once()
                self.assertNotIn('ELECTRON_RUN_AS_NODE',launch.call_args.kwargs['env'])
                self.assertEqual(verification.grade,EvidenceGrade.NOT_OBSERVED)
            finally:
                controller.close()

    def test_gemini_transport_is_strict_and_does_not_send_private_memory(self):
        calls = []
        def create(**kwargs):
            calls.append(kwargs)
            return SimpleNamespace(choices=[SimpleNamespace(finish_reason='stop',
                message=SimpleNamespace(content=json.dumps({'goal':'greet','response':'Hello','steps':[]})))],usage=None)
        provider = GeminiProvider(client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))))
        with tempfile.TemporaryDirectory() as temp:
            controller = CompanionController(AsherConfig.load(temp))
            try:
                result = provider.plan('Say hello',context={'local_memory':'private fixture'},tool_schemas=[],registry=controller.registry)
                self.assertEqual(result.provider,'gemini')
                self.assertTrue(calls[0]['response_format']['json_schema']['strict'])
                self.assertFalse(calls[0]['stream'])
                self.assertNotIn('private fixture',json.dumps(calls[0]))
                calls.clear()
                provider.client.chat.completions.create = lambda **kwargs: SimpleNamespace(choices=[SimpleNamespace(finish_reason='length')])
                with self.assertRaises(ProviderError):
                    provider.plan('Say hello',context={},tool_schemas=[],registry=controller.registry)
            finally:
                controller.close()

    def test_project_picker_handoff_is_in_the_spoken_reply(self):
        from asher.tools.windows import WindowsAppTools
        with tempfile.TemporaryDirectory() as temp:
            controller = CompanionController(replace(AsherConfig.load(temp),dry_run=False))
            try:
                with patch.object(WindowsAppTools,'_editor_executable',return_value=Path(temp)/'Antigravity.exe'), \
                     patch.object(WindowsAppTools,'_project_windows',return_value=[]), \
                     patch('asher.tools.windows.subprocess.Popen'):
                    reply = controller.handle_text('open Antigravity and open this project',controller.create_owner_session())
                self.assertEqual(reply.outcome.value,'dispatched_unverified')
                self.assertIn('Add Folder',reply.text)
            finally:
                controller.close()

    def test_private_voice_request_requires_explicit_local_review(self):
        from asher.ui.companion_adapter import CompanionDesktopController
        from asher.voice.runtime import VoiceRuntimeEvent
        from asher.agent.loop import ExecutionUpdate
        from asher.agent.controller import CompanionReply
        from tests.test_voice_reliability import SilentTTS
        with tempfile.TemporaryDirectory() as temp:
            controller = CompanionController(AsherConfig.load(temp))
            adapter = CompanionDesktopController(controller,tts=SilentTTS())
            try:
                adapter._on_voice_event(VoiceRuntimeEvent('transcript','send hello to Demo',request_id='voice-1'))
                reply = CompanionReply('Denied',updates=(ExecutionUpdate('denied',
                    'This capability is unavailable in shared microphone mode','fixture'),))
                with patch.object(adapter,'submit_text') as submit:
                    adapter._on_voice_event(VoiceRuntimeEvent('reply','Denied',reply=reply,request_id='voice-1'))
                    self.assertEqual(adapter.pending_action().action,'voice.review')
                    submit.assert_not_called()
                    adapter.approve_pending()
                    submit.assert_called_once_with('send hello to Demo')
                adapter._on_voice_event(VoiceRuntimeEvent('reply','Denied',reply=reply,request_id='voice-1'))
                adapter.stop_current_task()
                self.assertIsNone(adapter.pending_action())
            finally:
                adapter.close()
                controller.close()

    def test_whatsapp_observer_rejects_browser_windows_with_the_same_title(self):
        from asher.tools.whatsapp import PywinautoWhatsAppObserver
        native = SimpleNamespace(handle=1,element_info=SimpleNamespace(name='WhatsApp'),
            is_visible=lambda:True,is_enabled=lambda:True)
        browser = SimpleNamespace(handle=2,element_info=SimpleNamespace(name='WhatsApp'),
            is_visible=lambda:True,is_enabled=lambda:True)
        observer = PywinautoWhatsAppObserver(desktop_factory=lambda **kwargs:SimpleNamespace(windows=lambda:[native,browser]))
        with patch('asher.tools.whatsapp.window_process_id',side_effect=lambda h:h), \
             patch('asher.tools.whatsapp.process_package_family',return_value='5319275A.WhatsAppDesktop_cv1g1gvanyjgm'), \
             patch('asher.tools.whatsapp.process_image',side_effect=lambda pid:'WhatsApp.Root.exe' if pid==1 else 'msedgewebview2.exe'):
            self.assertEqual(observer._desktop_windows(),(native,))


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
