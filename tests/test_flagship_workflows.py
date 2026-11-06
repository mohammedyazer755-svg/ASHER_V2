"""Command-to-UI integration contracts with real policy, storage, and tools.

OS launch/media/browser and model transport boundaries are mocked. These are
not measurements of recognition accuracy or live hardware performance.
"""
from __future__ import annotations

from dataclasses import replace
from itertools import count
import io
import json
import os
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlparse
from uuid import UUID

from asher.agent.controller import CompanionController
from asher.config import AsherConfig
from asher.core.cancellation import CancelledError
from asher.security.strong_auth import StrongAuthResult
from asher.tools.windows import AppCatalog, AppEntry, AppResolution
from asher.ui.companion_adapter import CompanionDesktopController
from asher.voice.wakeword import match_wake_phrase


class _VerifiedDevice:
    def verify(self, prompt):
        return StrongAuthResult(True, 'fixture_device', 'Verified test device')


class _SilentTTS:
    selected_profile_name = 'asher_male'
    selected_profile = SimpleNamespace(name='asher_male', speed=1., style='', provider='sapi')
    is_speaking = False
    def stop(self): return 0
    def speak_async(self, text, **kwargs): return None
    def close(self, **kwargs): pass


class FlagshipWorkflowTests(unittest.TestCase):
    def setUp(self):
        environment = patch.dict(os.environ, {'OPENAI_API_KEY': '', 'ASHER_OLLAMA_URL': 'http://127.0.0.1:11434'})
        environment.start(); self.addCleanup(environment.stop)
        directory = tempfile.TemporaryDirectory(prefix='asher-flagship-')
        self.addCleanup(directory.cleanup)
        # Live branches are exercised only with the OS boundaries below mocked.
        self.config = replace(AsherConfig.load(directory.name), dry_run=False)
        self.companion = CompanionController(self.config, strong_authenticator=_VerifiedDevice())
        self.companion.planner.openai = None
        self.companion.planner.ollama = None
        self.adapter = CompanionDesktopController(self.companion, tts=_SilentTTS(), strong_authenticator=_VerifiedDevice())
        self.addCleanup(self.adapter.close)
        catalog = patch.object(AppCatalog, 'resolve', return_value=AppResolution(AppEntry('Calculator', 'fixture', ('calc.exe',))))
        catalog.start(); self.addCleanup(catalog.stop)

    def submit(self, voice_command):
        wake = match_wake_phrase(voice_command)
        self.assertTrue(wake.detected)
        return self.adapter.submit_text(wake.command)

    def outcome(self, tool_name):
        return next(t for t in reversed(self.adapter.conversation()) if t.kind == 'tool' and t.tool_name == tool_name)

    def assert_audited(self, request_id, event='tool_completed'):
        self.assertEqual(UUID(request_id).version, 4)
        self.assertTrue(any(r.event == event and r.request_id == request_id for r in self.adapter.audit_records()))

    def test_app_launch_observation_reaches_tool_card_with_pid(self):
        from asher.ui.conversation_home import tool_outcome_label
        process = Mock(pid=14208); process.poll.return_value = None
        with patch('asher.tools.windows.subprocess.Popen', return_value=process) as launch, patch('asher.tools.windows.visible_windows', side_effect=[[], [(27, 'Calculator')], [(27, 'Calculator')]]), patch('asher.tools.windows.window_process_id', return_value=14208), patch('asher.tools.windows.process_image', return_value='calc.exe'):
            reply = self.submit('Hey Asher, open calculator')
        launch.assert_called_once_with(['calc.exe'], shell=False)
        turn = self.outcome('app.open')
        self.assertTrue(turn.tool_success)
        self.assertEqual(turn.outcome, 'verified')
        self.assertIn('PID 14208', tool_outcome_label(turn))
        self.assertEqual(turn.request_id, reply.request_id)
        self.assert_audited(reply.request_id)

    def test_launch_without_observed_window_never_claims_success(self):
        process = Mock(pid=14208); process.poll.return_value = 0
        # Deterministically expire the verification loop without an eight-second wait.
        with patch('asher.tools.windows.subprocess.Popen', return_value=process), patch('asher.tools.windows.visible_windows', return_value=[]), patch('asher.tools.windows.time', SimpleNamespace(monotonic=Mock(side_effect=count(0., 10.)), sleep=Mock(), time=lambda: 0.)):
            self.submit('Hey Asher, open calculator')
        self.assertEqual(self.outcome('app.open').outcome, 'dispatched_unverified')
        self.assertIn('no matching window', self.outcome('app.open').message)

    def test_volume_system_execution_reads_before_and_after_core_audio(self):
        class FakeEndpoint:
            volume = [0.35]
            muted = [False]
            def __enter__(self): return self
            def __exit__(self, *_args): return None
            def read(self): return SimpleNamespace(volume=self.volume[0], muted=self.muted[0])
            def set_volume(self, value): self.volume[0] = value
            def set_muted(self, value): self.muted[0] = value
        with patch('asher.tools.system.WindowsCoreAudioEndpoint', FakeEndpoint):
            for command, name, expected in (
                ('Hey Asher, volume up', 'system.volume_up', 'Volume adjusted: 35% → 45%'),
                ('Hey Asher, volume down', 'system.volume_down', 'Volume adjusted: 45% → 35%'),
                ('Hey Asher, mute', 'system.toggle_mute', 'System audio muted'),
            ):
                reply = self.submit(command)
                result = self.outcome(name)
                self.assertTrue(result.tool_success)
                self.assertEqual(result.outcome, 'verified')
                self.assertEqual(result.message, expected)
                self.assertTrue(any(item['kind'] == 'core_audio_endpoint' for item in result.evidence))
                self.assert_audited(reply.request_id)
        reply = self.submit('Hey Asher, what time is it')
        self.assertTrue(self.outcome('system.local_time').tool_success)
        self.assert_audited(reply.request_id)

    def test_web_search_plans_encodes_and_observes_browser_dispatch(self):
        with patch('asher.tools.browser.webbrowser.open', return_value=True) as browse, patch('asher.tools.browser.visible_windows', side_effect=[[], [(28, 'Google Chrome')]]):
            reply = self.submit('Hey Asher, search Google for binary search in Python')
        url = browse.call_args.args[0]
        self.assertEqual(urlparse(url).hostname, 'www.google.com')
        self.assertEqual(parse_qs(urlparse(url).query)['q'], ['binary search in python'])
        self.assertTrue(self.outcome('browser.search').tool_success)
        self.assertEqual(self.outcome('browser.search').outcome, 'dispatched_unverified')
        self.assert_audited(reply.request_id)

    def test_reasoning_runs_provider_validation_and_escaped_code_formatting(self):
        from asher.brain.providers import OllamaProvider
        from asher.ui.conversation_home import format_message_html
        self.companion.planner.ollama = OllamaProvider()
        answer = 'Binary search halves the search space.\n```python\ndef halve(items):\n    return items[:len(items) // 2]\n```\n<script>literal example</script>'
        plan = {'goal': 'Explain binary search', 'steps': [], 'response': answer}
        transport = io.BytesIO((json.dumps({'message': {'content': json.dumps(plan)}, 'done': True}) + '\n').encode())
        with patch('asher.brain.providers._urlopen', return_value=transport) as request, patch.object(OllamaProvider, '_verify_local_model'):
            reply = self.submit('Hey Asher, explain why binary search is faster and show Python code')
        body = json.loads(request.call_args.args[0].data)
        self.assertEqual(body['model'], 'qwen3.5:9b')
        self.assertFalse(body['think'])
        self.assertEqual(reply.message, answer)
        rendered = format_message_html(reply.message)
        self.assertIn('<pre', rendered)
        self.assertIn('def halve(items):', rendered)
        self.assertNotIn('<script>', rendered)
        self.assertIn('&lt;script&gt;', rendered)
        self.assertFalse(any(t.kind == 'tool' for t in self.adapter.conversation()))

    def test_memory_confirm_write_read_retrieve_and_persistence_roundtrip(self):
        reply = self.submit('Hey Asher, remember that project language is Python')
        self.assertEqual(self.adapter.list_memories(), ())
        pending = self.adapter.pending_action()
        self.assertIsNotNone(pending)
        self.assertEqual(pending.arguments['value'], 'Python')
        self.assertTrue(self.adapter.approve_pending())
        record = self.adapter.list_memories()[0]
        self.assertEqual((record.key, record.value), ('project language', 'Python'))
        self.assertEqual(record.source, 'explicit text')
        self.assertEqual(record.confidence, 1.0)
        self.assertIsNotNone(record.timestamp)
        found = self.submit('Hey Asher, recall project language')
        self.assertIn('Python', found.message)
        self.assertTrue(self.outcome('memory.search').tool_success)
        self.assert_audited(found.request_id)
        restored = CompanionController(self.config, strong_authenticator=_VerifiedDevice())
        stored = restored.memory_store.get(restored.owner, record.memory_id)
        self.assertEqual(stored.value, 'Python')
        self.assertEqual(stored.source, 'explicit text')
        self.assertEqual(stored.confidence, 1.0)
        self.assertNotEqual(reply.request_id, found.request_id)

    def test_cancel_mid_launch_terminates_owned_process_and_discards_late_outcome(self):
        entered, terminated = threading.Event(), threading.Event()
        process = Mock(pid=14208)
        process.poll.side_effect = lambda: 0 if terminated.is_set() else None
        process.terminate.side_effect = terminated.set
        def windows():
            if launch.called: entered.set()
            return []
        errors = []
        def execute():
            try: self.adapter.submit_text('open calculator')
            except CancelledError as error: errors.append(error)
        with patch('asher.tools.windows.subprocess.Popen', return_value=process) as launch, patch('asher.tools.windows.visible_windows', side_effect=windows):
            worker = threading.Thread(target=execute)
            worker.start()
            try:
                self.assertTrue(entered.wait(2), 'Launch never entered verification')
                identity = self.adapter.status().request_id
                self.adapter.stop_current_task()
                self.assertTrue(terminated.wait(1))
            finally:
                self.adapter.stop_current_task()
                worker.join(3)
        self.assertFalse(worker.is_alive())
        self.assertTrue(errors)
        process.terminate.assert_called_once()
        self.assertFalse(any(t.kind == 'tool' and t.tool_success for t in self.adapter.conversation()))
        self.assert_audited(identity, 'request_cancelled')
        self.assertFalse(self.companion.emergency_stopped)
