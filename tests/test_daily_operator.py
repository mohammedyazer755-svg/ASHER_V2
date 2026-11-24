"""Daily-operation regressions. Providers and device authentication are fixtures."""
from dataclasses import replace
import json
import importlib.util
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
import wave
from unittest.mock import patch

from asher.agent.controller import CompanionController
from asher.brain.providers import GeminiProvider, ProviderError
from asher.config import AsherConfig
from asher.core.cancellation import CancellationToken, CancelledError
from asher.tools.registry import ToolContext
from asher.tools.system import SystemTools
from asher.types import ActionOutcome, ToolCall


SNAPSHOT = {'cpu_percent':15.0, 'ram_percent':50, 'ram_available_gib':12,
            'ram_total_gib':24, 'system_drive_free_gib':75}


class DailyOperatorTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix='asher-daily-unit-')
        self.addCleanup(directory.cleanup)
        self.controller = CompanionController(replace(AsherConfig.load(directory.name), dry_run=False))
        self.addCleanup(self.controller.close)
        self.session = self.controller.create_owner_session()

    def test_gemini_file_request_has_small_relevant_union(self):
        schemas = self.controller.registry.schemas_for(self.session)
        original = json.dumps(schemas, sort_keys=True)
        selected = GeminiProvider.select_tool_schemas('Create notes.txt in this folder', schemas)
        names = {item['name'] for item in selected}
        self.assertLessEqual(len(selected), 10)
        self.assertIn('files.write_text', names)
        self.assertIn('files.mkdir', names)
        self.assertNotIn('routine.approve', names)
        self.assertNotIn('whatsapp.send', names)
        self.assertEqual(json.dumps(schemas, sort_keys=True), original)

    def test_gemini_compound_request_retains_both_tool_families(self):
        selected = GeminiProvider.select_tool_schemas('Bring up Calculator and read the time',
            self.controller.registry.schemas_for(self.session))
        names = {item['name'] for item in selected}
        self.assertIn('app.open', names)
        self.assertIn('system.local_time', names)

    def test_gemini_selection_never_adds_an_unavailable_tool(self):
        schema = self.controller.registry.get('system.local_time').function_schema()
        self.assertEqual(GeminiProvider.select_tool_schemas('Send a WhatsApp message', [schema]), [])

    def test_real_transport_shape_uses_reduced_strict_schema_and_rejects_other_tools(self):
        captured = []
        payload = {'goal':'create note','response':'','steps':[
            {'id':'write','tool':'files.write_text','arguments':{'path':'C:/fixture/notes.txt','content':'hello'},
             'description':'Create the requested note','depends_on':[]}]}

        def create(**kwargs):
            captured.append(kwargs)
            return SimpleNamespace(choices=[SimpleNamespace(finish_reason='stop',
                message=SimpleNamespace(content=json.dumps(payload)))], usage=None)

        provider = GeminiProvider(client=SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create))))
        schemas = self.controller.registry.schemas_for(self.session)
        result = provider.plan('Create notes.txt in C:/fixture', context={'local_memory':'private fixture'},
                               tool_schemas=schemas, registry=self.controller.registry)
        self.assertEqual(result.steps[0].call.tool_name, 'files.write_text')
        output = captured[0]['response_format']['json_schema']
        self.assertTrue(output['strict'])
        self.assertLessEqual(len(output['schema']['properties']['steps']['items']['anyOf']), 10)
        self.assertNotIn('private fixture', json.dumps(captured))
        payload['steps'][0]['tool'] = 'app.open'
        payload['steps'][0]['arguments'] = {'app_name':'calculator'}
        with self.assertRaises(ProviderError):
            provider.plan('Create notes.txt', context={}, tool_schemas=schemas, registry=self.controller.registry)

    def test_compound_reply_includes_observed_resources_and_clock(self):
        with patch.object(SystemTools, '_resource_snapshot', return_value=SNAPSHOT) as observe:
            reply = self.controller.handle_text('system status and what time is it', self.session)
        self.assertEqual(reply.outcome, ActionOutcome.VERIFIED)
        self.assertIn('CPU 15.0%', reply.text)
        self.assertIn('It is ', reply.text)
        self.assertEqual(observe.call_count, 2)

    def test_resource_failure_is_truthful_and_has_no_fake_values(self):
        with patch.object(SystemTools, '_resource_snapshot', side_effect=OSError):
            reply = self.controller.handle_text('why is my laptop slow', self.session)
        self.assertEqual(reply.outcome, ActionOutcome.FAILED)
        self.assertIn('unavailable', reply.text)
        self.assertNotIn('%', reply.text)

    def test_resource_request_is_cancellable_before_observation(self):
        token = CancellationToken()
        token.cancel()
        with patch.object(SystemTools, '_resource_snapshot') as observe:
            with self.assertRaises(CancelledError):
                self.controller.registry.execute(ToolCall('system.resources', {}),
                    ToolContext(self.session, token, False))
        observe.assert_not_called()

    def test_shared_voice_resources_are_public_and_private_actions_still_denied(self):
        with patch.dict(os.environ, {'ASHER_SHARED_VOICE':'1'}):
            session = self.controller.create_shared_voice_session()
            with patch.object(SystemTools, '_resource_snapshot', return_value=SNAPSHOT):
                reply = self.controller.handle_text('system status', session)
            self.assertEqual(reply.outcome, ActionOutcome.VERIFIED)
            names = {row['name'] for row in self.controller.registry.schemas_for(session)}
            self.assertNotIn('memory.search', names)
            self.assertNotIn('files.write_text', names)

    def test_clock_can_interrupt_ideation_without_discarding_the_idea(self):
        from asher.brain.plans import ProposedPlan
        with patch.object(self.controller.planner, 'plan', return_value=ProposedPlan('idea', response='Tell me more')):
            self.controller.handle_text('I have an idea for a habit tracker', self.session)
        reply = self.controller.handle_text('what time is it', self.session)
        self.assertEqual(reply.outcome, ActionOutcome.VERIFIED)
        plan = self.controller.handle_text('make a plan for it', self.session)
        self.assertIn('habit tracker', plan.text)

    @unittest.skipUnless(importlib.util.find_spec('faster_whisper'), 'Optional speech decoder is absent')
    def test_installed_audio_decoder_accepts_the_runtime_pcm_wav_format(self):
        from faster_whisper.audio import decode_audio
        with tempfile.TemporaryDirectory(prefix='asher-decoder-') as directory:
            path = Path(directory) / 'public-silence.wav'
            with wave.open(str(path), 'wb') as target:
                target.setnchannels(1)
                target.setsampwidth(2)
                target.setframerate(16000)
                target.writeframes(b'\0\0' * 1600)
            decoded = decode_audio(str(path), sampling_rate=16000)
        self.assertEqual(len(decoded), 1600)
        self.assertEqual(float(abs(decoded).max()), 0.0)

    @unittest.skipUnless(os.name == 'nt', 'PowerShell launcher is Windows-only')
    def test_launcher_respects_configured_consent_and_explicit_local_override(self):
        env = dict(os.environ, ASHER_CLOUD_PROVIDER='gemini', GEMINI_API_KEY='fixture-only',
                   ASHER_REASONING_MODE='cloud_first', ASHER_ALLOW_CLOUD_REASONING='true')
        launcher = Path(__file__).resolve().parents[1] / 'start_asher_live.ps1'
        command = ['powershell.exe','-NoProfile','-ExecutionPolicy','Bypass','-File',str(launcher),'-CheckOnly']
        online = subprocess.run(command, env=env, capture_output=True, text=True, timeout=15)
        self.assertEqual(online.returncode, 0, online.stderr)
        self.assertIn('cloud_first using gemini', online.stdout)
        local = subprocess.run(command+['-Local'], env=env, capture_output=True, text=True, timeout=15)
        self.assertEqual(local.returncode, 0, local.stderr)
        self.assertIn('Local reasoning', local.stdout)
        env.update(ASHER_REASONING_MODE='offline_only', ASHER_ALLOW_CLOUD_REASONING='false')
        key_only = subprocess.run(command, env=env, capture_output=True, text=True, timeout=15)
        self.assertEqual(key_only.returncode, 0, key_only.stderr)
        self.assertIn('Local reasoning', key_only.stdout)


if __name__ == '__main__':
    unittest.main()
