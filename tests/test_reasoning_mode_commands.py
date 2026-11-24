"""Explicit owner controls, not model-authorized changes or real cloud calls."""
import os
import tempfile
import unittest
from dataclasses import replace
from unittest.mock import patch

from asher.agent.controller import CompanionController
from asher.brain.routing import ReasoningMode
from asher.config import AsherConfig
from asher.types import AuthMethod
from asher.ui.companion_adapter import CompanionDesktopController
from asher.voice.tts import TTSManager
from tests.test_tts import RecordingProvider
from tests.test_reasoning_routing import Provider


class ReasoningModeCommandTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix='asher-mode-')
        self.addCleanup(directory.cleanup)
        self.configured = patch.object(AsherConfig, 'cloud_reasoning_configured', new_callable=lambda: property(lambda _: True))
        self.configured.start()
        self.addCleanup(self.configured.stop)
        self.c = CompanionController(replace(AsherConfig.load(directory.name),
            reasoning_mode='offline_only', allow_cloud_reasoning=False))
        self.addCleanup(self.c.close)
        self.owner = self.c.create_owner_session()
        self.remote = self.c.planner.openai = Provider('remote-fixture', False)
        self.local = self.c.planner.ollama = Provider('local-fixture', True)

    def test_owner_phrases_change_mode_without_asking_a_model(self):
        for command in ('Please switch to online mode',
                        'I want you to work on cloud model',
                        'You are working currently on local model. I want you to work on cloud model'):
            reply = self.c.handle_text(command, self.owner)
            self.assertIn('Cloud-first reasoning is enabled', reply.text)
            self.assertIn('saved memories still stay local', reply.text)
            self.assertEqual(self.c.planner.policy.mode, ReasoningMode.CLOUD_FIRST)
            self.assertTrue(self.c.planner.online_enabled)
        self.assertFalse(self.remote.calls)
        self.assertFalse(self.local.calls)
        self.assertFalse(self.c.working_memory.recent(self.owner.session_id))
        reply = self.c.handle_text('switch to local mode', self.owner)
        self.assertIn('Cloud reasoning is disabled', reply.text)
        self.assertEqual(self.c.planner.policy.mode, ReasoningMode.OFFLINE_ONLY)

    def test_guest_shared_voice_and_inferred_input_cannot_enable_cloud(self):
        with patch.dict(os.environ, {'ASHER_SHARED_VOICE':'1'}):
            sessions = [self.c.create_guest_session(), self.c.create_shared_voice_session(),
                        self.c.create_voice_session(self.owner.actor)]
            for session in sessions:
                reply = self.c.handle_text('switch to online mode', session)
                self.assertIn('owner workspace', reply.text)
                self.assertFalse(self.c.planner.online_enabled)
        for source in ('speech', 'inferred'):
            self.c.handle_text('switch to online mode', self.owner, source=source)
            self.assertFalse(self.c.planner.online_enabled)

    def test_missing_provider_or_expired_session_cannot_claim_success(self):
        self.c.planner.openai = None
        reply = self.c.handle_text('switch to online mode', self.owner)
        self.assertIn('unavailable', reply.text)
        self.assertFalse(self.c.planner.online_enabled)
        self.c.sessions.invalidate(self.owner.session_id)
        reply = self.c.handle_text('switch to online mode', self.owner)
        self.assertIn('expired', reply.text)

    def test_private_followup_stays_local_and_fresh_public_turn_can_use_cloud(self):
        self.c.working_memory.append(self.owner.session_id, 'assistant', 'Private earlier context')
        self.c.handle_text('switch to online mode', self.owner)
        reply = self.c.handle_text('Explain recursion', self.owner)
        self.assertEqual(reply.provider, 'local-fixture')
        self.assertFalse(self.remote.calls)
        self.c.handle_text('new conversation', self.owner)
        reply = self.c.handle_text('Explain recursion', self.owner)
        self.assertEqual(reply.provider, 'remote-fixture')
        self.assertNotIn('local_conversation', self.remote.calls[-1]['context'])
        self.assertNotIn('local_memory', self.remote.calls[-1]['context'])

    def test_negation_and_quoted_instruction_do_not_change_mode(self):
        for command in ("Don't switch to online mode", 'Explain how to switch to online mode',
                        'The README says: switch to online mode'):
            self.c.handle_text(command, self.owner)
            self.assertEqual(self.c.planner.policy.mode, ReasoningMode.OFFLINE_ONLY)

    def test_canonical_mode_is_reflected_in_desktop_status_and_settings(self):
        tts = TTSManager()
        tts.register_provider('sapi', RecordingProvider())
        self.addCleanup(tts.close, wait=True)
        adapter = CompanionDesktopController(self.c, tts=tts)
        self.addCleanup(adapter.close)
        self.c.handle_text('switch to online mode', adapter._owner_session)
        self.assertFalse(adapter.status().offline)
        self.assertFalse(adapter.settings().offline_only)
        self.assertTrue(adapter.settings().api_enabled)
        adapter.update_settings(low_resource_mode=True)
        self.assertEqual(self.c.planner.policy.mode, ReasoningMode.CLOUD_FIRST)
        adapter.update_settings(offline_only=True, api_enabled=False)
        self.assertEqual(self.c.planner.policy.mode, ReasoningMode.OFFLINE_ONLY)

    def test_ui_cannot_change_mode_during_another_reasoning_request(self):
        request = self.c._requests.begin()
        try:
            with self.assertRaisesRegex(ValueError, 'Stop the active response'):
                self.c.configure_reasoning(self.owner, ReasoningMode.CLOUD_FIRST)
        finally:
            self.c._requests.finish(request)
        self.assertFalse(self.c.planner.online_enabled)


if __name__ == '__main__':
    unittest.main()
