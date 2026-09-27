import os
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch, Mock

from asher.agent.controller import CompanionController
from asher.config import AsherConfig
from asher.security.policy import DecisionKind, ToolPolicy
from asher.types import AuthMethod, Role, RiskLevel
from asher.voice.runtime import VoiceRuntime, load_active_voiceguard_verifier
from asher.ui.companion_adapter import CompanionDesktopController
from setup_brain import save_model

class SharedReleaseTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.controller = CompanionController(AsherConfig.load(self.directory.name))

    def test_shared_is_explicit_and_never_claims_owner_identity(self):
        with patch.dict(os.environ, {'ASHER_SHARED_VOICE':'0'}):
            with self.assertRaises(PermissionError):
                self.controller.create_shared_voice_session()
        with patch.dict(os.environ, {'ASHER_SHARED_VOICE':'1'}):
            session = self.controller.create_shared_voice_session()
            self.assertEqual(session.actor.role, Role.GUEST)
            self.assertEqual(session.auth_method, AuthMethod.SHARED_LOCAL)
            self.assertTrue(self.controller._active_session(session))
        with patch.dict(os.environ, {'ASHER_SHARED_VOICE':'0'}):
            self.assertFalse(self.controller._active_session(session))

    def test_shared_allows_app_but_never_private_memory_or_unconfirmed_sensitive_tools(self):
        with patch.dict(os.environ, {'ASHER_SHARED_VOICE':'1'}):
            session = self.controller.create_shared_voice_session()
            policy = self.controller.registry.policy
            self.assertTrue(policy.evaluate(ToolPolicy('open_app',RiskLevel.HARMLESS_LOCAL),session).allowed)
            self.assertEqual(policy.evaluate(ToolPolicy('private_memory',RiskLevel.HARMLESS_LOCAL),session).kind,DecisionKind.DENY)
            self.assertEqual(policy.evaluate(ToolPolicy('computer_control',RiskLevel.SENSITIVE),session).kind,DecisionKind.REQUIRE_STRONG_AUTH)
            self.assertEqual(policy.evaluate(ToolPolicy('security',RiskLevel.FINANCIAL_OR_SECURITY),session).kind,DecisionKind.DENY)
            schemas=repr(self.controller.registry.schemas_for(session))
            self.assertIn('app.open',schemas)
            self.assertNotIn('memory.search',schemas)

    def test_guest_secure_mode_still_denies_app(self):
        guest=self.controller.create_guest_session()
        self.assertEqual(self.controller.registry.policy.evaluate(ToolPolicy('open_app',RiskLevel.HARMLESS_LOCAL),guest).kind,DecisionKind.DENY)

    def test_shared_runtime_skips_verifier_and_loader(self):
        with patch.dict(os.environ, {'ASHER_SHARED_VOICE':'1'}):
            # No controller attributes may be read to load ECAPA in this mode.
            self.assertIsNone(load_active_voiceguard_verifier(object()))
            verifier=Mock()
            runtime=VoiceRuntime(self.controller, voiceguard=verifier, tts=Mock())
            session=runtime._authenticate_speaker(None)
            verifier.authenticate.assert_not_called()
            self.assertEqual(session.auth_method,AuthMethod.SHARED_LOCAL)

    def test_shared_real_command_pipeline_executes_and_stop_cancels(self):
        with patch.dict(os.environ, {'ASHER_SHARED_VOICE':'1'}):
            session=self.controller.create_shared_voice_session()
            reply=self.controller.handle_text('open calculator',session)
            self.assertTrue(any(u.result and u.result.success and u.result.dry_run for u in reply.updates),repr(reply))
            self.controller.emergency_stop()
            reply=self.controller.handle_text('open calculator',session)
            self.assertFalse(any(u.result and u.result.success for u in reply.updates))

    def test_desktop_reuses_transcriber_and_warmup_never_opens_microphone(self):
        desktop=CompanionDesktopController(self.controller)
        self.addCleanup(desktop.close)
        one=desktop._get_transcriber()
        self.assertIs(one,desktop._get_transcriber())
        self.assertIs(desktop._build_voice_runtime().transcriber, desktop._build_voice_runtime().transcriber)
        with patch.object(one,'load',return_value=one) as load:
            desktop.prepare_voice_background()
            desktop._warmup_thread.join(timeout=2)
            self.assertFalse(desktop.status().microphone_active)
            self.assertIn('Speech ready',desktop.status().message)
            desktop.prepare_voice_background()
            self.assertEqual(load.call_count,1)

    def test_shared_pending_ui_resolves_original_session_without_elevation(self):
        desktop=CompanionDesktopController(self.controller)
        self.addCleanup(desktop.close)
        with patch.dict(os.environ, {'ASHER_SHARED_VOICE':'1'}):
            session=self.controller.create_shared_voice_session()
            reply=self.controller.handle_text('take a screenshot',session)
            self.assertIsNotNone(reply.confirmation_id)
            self.assertEqual(desktop._pending_session(reply.confirmation_id),session)
            self.assertTrue(desktop.reject_pending())

    def test_brain_setting_preserves_other_values_and_backs_up(self):
        path=Path(self.directory.name)/'.env'
        old='OPENAI_API_KEY=do-not-display\nASHER_OLLAMA_MODEL=missing\nASHER_MIC_INDEX=3\n'
        path.write_text(old)
        save_model(path,'qwen2.5:3b')
        self.assertIn('ASHER_MIC_INDEX=3',path.read_text())
        self.assertIn('ASHER_OLLAMA_MODEL=qwen2.5:3b',path.read_text())
        self.assertEqual(next(path.parent.glob('.env.backup-*')).read_text(),old)
        with self.assertRaises(ValueError):save_model(path,'model\nOTHER=1')

    def test_sensitive_shared_approval_requires_device_verification(self):
        from types import SimpleNamespace
        desktop=CompanionDesktopController(self.controller)
        self.addCleanup(desktop.close)
        with patch.dict(os.environ, {'ASHER_SHARED_VOICE':'1'}):
            session=self.controller.create_shared_voice_session()
            reply=self.controller.handle_text('take a screenshot',session)
            denied=self.controller.approve(reply.confirmation_id,desktop._owner_session,device_authenticated=False)
            self.assertIn('different authenticated session',denied.text)
            with patch.object(self.controller.strong_authenticator,'verify',return_value=SimpleNamespace(verified=False)):
                self.assertFalse(desktop.approve_pending())
            self.assertIsNotNone(desktop.pending_action())
            with patch.object(self.controller.strong_authenticator,'verify',return_value=SimpleNamespace(verified=True)):
                self.assertTrue(desktop.approve_pending())
            self.assertIsNone(desktop.pending_action())

    def test_brain_setup_saves_only_after_valid_reply(self):
        import setup_brain
        from asher.brain.plans import ProposedPlan
        from contextlib import redirect_stdout
        import io
        root=Path(self.directory.name)
        with patch.object(setup_brain,'ROOT',root), patch.object(AsherConfig,'load',return_value=self.controller.config), patch.object(setup_brain,'model_names',return_value=['test-model']), patch('builtins.input',return_value='1'), redirect_stdout(io.StringIO()):
            with patch('asher.brain.providers.OllamaProvider.plan',return_value=ProposedPlan('test',response='')):
                with self.assertRaises(ValueError):setup_brain.main()
                self.assertFalse((root/'.env').exists())
            with patch('asher.brain.providers.OllamaProvider.plan',return_value=ProposedPlan('test',response='Machine learning learns patterns from data.')):
                self.assertEqual(setup_brain.main(),0)
                self.assertIn('ASHER_OLLAMA_MODEL=test-model',(root/'.env').read_text())
