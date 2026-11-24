"""Exact-context consent fixtures. No cloud, native authentication or speech."""
from dataclasses import replace
import json
import os
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import patch, Mock

from asher.agent.controller import CompanionController
from asher.brain.plans import ProposedPlan
from asher.brain.providers import ProviderError
from asher.brain.routing import ReasoningRoute
from asher.config import AsherConfig
from asher.security.strong_auth import StrongAuthResult
from asher.types import ActionOutcome
from asher.ui.companion_adapter import CompanionDesktopController
from tests.test_reasoning_routing import Provider
from tests.test_voice_reliability import SilentTTS


class FixtureDeviceProof:
    def verify(self,_): return StrongAuthResult(True,'fixture-only','Not real Windows Hello')


class FakeGemini:
    name, model, offline = 'gemini','gemini-fixture',False
    def __init__(self): self.calls=[]; self.fail=False
    def plan(self, command, **kwargs):
        self.calls.append((command,kwargs))
        if self.fail: raise ProviderError('Synthetic transport failure')
        return ProposedPlan('reply',response='A calm, concise fixture answer.',provider='gemini',offline=False,
            route=ReasoningRoute('gemini',self.model,False,'used'))


class ReviewedContextTests(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory(prefix='asher-reviewed-context-')
        self.addCleanup(directory.cleanup)
        self.root=directory.name
        configured=patch.object(AsherConfig,'cloud_reasoning_configured',property(lambda _:True))
        configured.start();self.addCleanup(configured.stop)
        self.c=self.make_controller()
        self.s=self.c.create_owner_session()
        self.cloud=self.c.planner.openai
        self.marker='TRANSIENT_CHAT_SENTINEL'
        self.c.working_memory.append(self.s.session_id,'user',self.marker)

    def make_controller(self):
        c=CompanionController(replace(AsherConfig.load(self.root),dry_run=False,cloud_provider='gemini',
            reasoning_mode='cloud_first',allow_cloud_reasoning=True),strong_authenticator=FixtureDeviceProof())
        c.planner.openai=FakeGemini()
        c.planner.ollama=Provider('ollama',True)
        self.addCleanup(c.close)
        return c

    def preview(self, selection='chat'):
        reply=self.c.handle_text(f'preview cloud reply with {selection}: Explain my current idea.',self.s)
        self.assertEqual(reply.outcome,ActionOutcome.WAITING_OWNER)
        self.assertIsNotNone(reply.confirmation_id)
        self.assertFalse(self.cloud.calls)
        return reply

    def approve(self,reply):
        return self.c.approve(reply.confirmation_id,self.s,device_authenticated=True)

    def test_exact_preview_is_sent_once_only_after_device_approval(self):
        reply=self.preview()
        pending=self.c.registry.confirmations.get(reply.confirmation_id)
        self.assertIn(self.marker,pending.preview['outbound_request'])
        self.assertEqual(pending.preview['provider'],'gemini')
        result=self.approve(reply)
        self.assertEqual(len(self.cloud.calls),1)
        self.assertEqual(self.cloud.calls[0][0],pending.preview['outbound_request'])
        self.assertEqual(self.cloud.calls[0][1]['context'],{})
        self.assertEqual(self.cloud.calls[0][1]['tool_schemas'],[])
        self.assertIn('fixture answer',result.text)
        self.assertEqual(result.outcome,ActionOutcome.DISPATCHED_UNVERIFIED)
        self.assertIn('not independently fact-checked',result.text)
        self.c.approve(reply.confirmation_id,self.s,device_authenticated=True)
        self.assertEqual(len(self.cloud.calls),1)

    def test_no_plaintext_snapshot_is_journaled_or_offered_to_models(self):
        reply=self.preview()
        self.assertNotIn(self.c.reviewed_cloud.NAME,{s['name'] for s in self.c.registry.schemas_for(self.s)})
        self.assertNotIn(self.marker,self.c.database.path.read_bytes().decode('latin1'))
        self.assertNotIn(self.marker,self.c.audit.path.read_text())
        self.c.reject(reply.confirmation_id,self.s)
        self.assertFalse(self.c.reviewed_cloud._drafts)
        self.c.approve(reply.confirmation_id,self.s,device_authenticated=True)
        self.assertFalse(self.cloud.calls)

    def test_shared_voice_guest_and_speech_cannot_create_private_preview(self):
        with patch.dict(os.environ,{'ASHER_SHARED_VOICE':'1'}):
            for session in (self.c.create_guest_session(),self.c.create_shared_voice_session()):
                reply=self.c.handle_text('preview cloud reply: Explain my current idea.',session)
                self.assertIsNone(reply.confirmation_id)
                self.assertIn('owner workspace',reply.text)
        reply=self.c.handle_text('preview cloud reply: Explain my current idea.',self.s,source='speech')
        self.assertIsNone(reply.confirmation_id)
        self.assertFalse(self.cloud.calls)

    def test_local_ui_boolean_without_device_proof_cannot_send(self):
        reply=self.preview()
        result=self.c.approve(reply.confirmation_id,self.s,device_authenticated=False)
        self.assertEqual(result.outcome,ActionOutcome.WAITING_OWNER)
        self.assertFalse(self.cloud.calls)

    def test_expired_or_tampered_preview_cannot_send(self):
        reply=self.preview()
        identity=next(iter(self.c.reviewed_cloud._drafts))
        draft=self.c.reviewed_cloud._drafts[identity]
        self.c.reviewed_cloud._drafts[identity]=replace(draft,payload=draft.payload+' TAMPERED')
        self.assertEqual(self.approve(reply).outcome,ActionOutcome.FAILED)
        self.assertFalse(self.cloud.calls)
        reply=self.preview()
        self.c.reviewed_cloud.clock=lambda:float('inf')
        self.assertEqual(self.approve(reply).outcome,ActionOutcome.FAILED)
        self.assertFalse(self.cloud.calls)

    def test_provider_and_project_changes_require_a_fresh_preview(self):
        reply=self.preview()
        self.c.planner.openai=FakeGemini()
        self.assertEqual(self.approve(reply).outcome,ActionOutcome.FAILED)
        self.assertFalse(self.cloud.calls)
        self.c.planner.openai=self.cloud
        reply=self.preview()
        with self.assertRaises(RuntimeError):
            self.c.select_project(self.s,'another')
        # Fault-inject a scope change beneath the public active-plan guard.
        self.c._session_projects[self.s.session_id]='another'
        self.assertEqual(self.approve(reply).outcome,ActionOutcome.FAILED)
        self.assertFalse(self.cloud.calls)

    def test_changed_or_deleted_memory_invalidates_selection(self):
        record=self.c.memory_store.put(self.s.actor,owner_id=self.s.actor.user_id,
            memory_type='preference_routine',key='current idea',value='A local plant reminder',
            source='explicit fixture',consented=True,confirmed=True)
        reply=self.preview('memories')
        self.assertIn('local plant reminder',self.c.registry.confirmations.get(reply.confirmation_id).preview['outbound_request'])
        self.c.memory_store.update(self.s.actor,record.memory_id,memory_type=record.memory_type,
            value='A book tracker',source='fixture correction',confirmed=True)
        self.assertEqual(self.approve(reply).outcome,ActionOutcome.FAILED)
        reply=self.preview('memories')
        self.c.memory_store.delete(self.s.actor,record.memory_id,confirmed=True)
        self.assertEqual(self.approve(reply).outcome,ActionOutcome.FAILED)
        self.assertFalse(self.cloud.calls)

    def test_context_selection_excludes_old_turns_and_other_projects(self):
        self.c.working_memory.clear(self.s.session_id)
        self.c.working_memory.append(self.s.session_id,'user','OLD_TURN_MUST_NOT_LEAVE')
        for i in range(4):self.c.working_memory.append(self.s.session_id,'user',f'fresh turn {i}')
        self.c.working_memory.append(self.s.session_id,'user','OTHER_PROJECT_MUST_NOT_LEAVE',project_id='other')
        reply=self.preview('chat')
        outbound=self.c.registry.confirmations.get(reply.confirmation_id).preview['outbound_request']
        self.assertNotIn('OLD_TURN',outbound)
        self.assertNotIn('OTHER_PROJECT',outbound)
        self.assertIn('fresh turn 3',outbound)

    def test_dry_run_and_transport_failure_never_blindly_replay(self):
        self.c.config=replace(self.c.config,dry_run=True)
        reply=self.preview()
        self.assertEqual(self.approve(reply).outcome,ActionOutcome.DRY_RUN)
        self.assertFalse(self.cloud.calls)
        self.c.config=replace(self.c.config,dry_run=False)
        reply=self.preview()
        self.cloud.fail=True
        self.assertEqual(self.approve(reply).outcome,ActionOutcome.FAILED)
        self.assertEqual(len(self.cloud.calls),1)
        self.c.approve(reply.confirmation_id,self.s,device_authenticated=True)
        self.assertEqual(len(self.cloud.calls),1)

    def test_stop_revoke_and_restart_do_not_recover_a_private_snapshot(self):
        reply=self.preview()
        self.c.emergency_stop()
        self.assertFalse(self.c.reviewed_cloud._drafts)
        self.c.approve(reply.confirmation_id,self.s,device_authenticated=True)
        self.assertFalse(self.cloud.calls)
        self.c.close()
        fresh=self.make_controller()
        self.assertFalse(fresh.reviewed_cloud._drafts)

    def test_normal_personal_followup_still_stays_local_without_a_preview(self):
        reply=self.c.handle_text('Explain my current idea',self.s)
        self.assertEqual(reply.provider,'ollama')
        self.assertFalse(self.cloud.calls)

    def test_actual_confirmation_view_displays_the_complete_outbound_text(self):
        from PySide6.QtWidgets import QApplication
        from asher.ui.views.approvals_view import ConfirmationPage
        app=QApplication.instance() or QApplication([])
        tts=SilentTTS()
        adapter=CompanionDesktopController(self.c,tts=tts)
        self.addCleanup(adapter.close)
        self.s=adapter._owner_session
        self.c.working_memory.append(self.s.session_id,'user',self.marker)
        reply=self.preview()
        page=ConfirmationPage(SimpleNamespace(approve_pending=lambda:None,reject_pending=lambda:None))
        try:
            page.refresh(adapter.pending_action())
            visible=json.loads(page.preview.toPlainText())
            pending=self.c.registry.confirmations.get(reply.confirmation_id)
            self.assertEqual(visible['outbound_request'],pending.preview['outbound_request'])
            self.assertTrue(page.approve.isEnabled())
            self.assertFalse(self.cloud.calls)
        finally:
            page.close()
            page.deleteLater()
            app.processEvents()

    def test_offline_revocation_and_secret_like_questions_fail_closed(self):
        reply=self.preview()
        self.c.planner.online_enabled=False
        self.assertEqual(self.approve(reply).outcome,ActionOutcome.FAILED)
        self.assertFalse(self.cloud.calls)
        rejected=self.c.handle_text('preview cloud reply: password=synthetic-only',self.s)
        self.assertIsNone(rejected.confirmation_id)
        self.assertFalse(self.cloud.calls)

    def test_private_reply_is_not_forwarded_to_another_cloud_voice_provider(self):
        tts=SilentTTS()
        tts.selected_profile=SimpleNamespace(name='online_female',provider='openai',speed=1.,style='')
        tts.selected_profile_name='online_female'
        tts.speak_async=Mock()
        adapter=CompanionDesktopController(self.c,tts=tts)
        self.addCleanup(adapter.close)
        self.s=adapter._owner_session
        self.c.working_memory.append(self.s.session_id,'user',self.marker)
        reply=self.preview()
        self.assertTrue(adapter.approve_pending())
        tts.speak_async.assert_not_called()


if __name__=='__main__': unittest.main()
