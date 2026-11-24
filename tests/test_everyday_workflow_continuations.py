"""Disposable controller/filesystem workflows; native UI and messaging are fixtures."""
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from asher.agent.controller import CompanionController
from asher.brain.deterministic import ContactResolver
from asher.config import AsherConfig
from asher.tools.registry import successful_result
from asher.tools.whatsapp import WhatsAppTools
from asher.tools.windows import AppCatalog, WindowsAppTools
from asher.types import ActionOutcome, AuthMethod, Evidence, EvidenceGrade, VerificationResult
from tests.test_conversation_continuity import FixtureAuth


class MessageFixture:
    def __init__(self): self.prepared=[]; self.sent=[]
    def prepare(self,contact): self.prepared.append(contact); return True
    def verify_target(self,contact): return True
    def send(self,contact,message,cancellation): self.sent.append((contact,message)); return True
    def verify(self,contact,message): return True


class EverydayWorkflowContinuations(unittest.TestCase):
    def setUp(self):
        directory=tempfile.TemporaryDirectory(prefix='asher-workflow-')
        self.addCleanup(directory.cleanup)
        self.root=Path(directory.name).resolve()
        self.project=self.root/'Voice AI'
        self.project.mkdir()
        self.c=CompanionController(replace(AsherConfig.load(self.root),dry_run=False),
            contact_resolver=ContactResolver(('Sara','Sarah','Sam Lee')),strong_authenticator=FixtureAuth())
        self.addCleanup(self.c.close)
        self.c.planner.openai=self.c.planner.ollama=None
        self.s=self.c.create_owner_session()
        self.messages=MessageFixture()
        self.windows=WindowsAppTools(AppCatalog(),project_roots=(self.root,))
        for definition in self.windows.definitions()+WhatsAppTools(self.messages,self.c.resolver).definitions():
            self.c.registry._tools[definition.name]=definition
        self.executable=self.root/'Antigravity.exe'
        executable=patch.object(self.windows,'_editor_executable',return_value=self.executable)
        executable.start();self.addCleanup(executable.stop)
        project_windows=patch.object(self.windows,'_project_windows',return_value=[(123,456)])
        self.project_windows=project_windows.start();self.addCleanup(project_windows.stop)
        launch=patch('asher.tools.windows.subprocess.Popen')
        self.launch=launch.start();self.addCleanup(launch.stop)
        original=self.c.registry.get('app.open')
        self.c.registry._tools['app.open']=replace(original,handler=lambda args,ctx:successful_result(
            ctx.metadata['call_id'],'app.open','Opened fixture editor.',
            (Evidence('window_observed','Fixture window',{'window_title':args['app_name']}),)),
            verifier=lambda *args:VerificationResult(EvidenceGrade.CONFIRMED,'Fixture window exists','fixture'))

    def test_missing_message_continues_without_repeating_recipient(self):
        first=self.c.handle_text('Send a WhatsApp message to Sarah',self.s)
        self.assertIn('message',first.text.casefold())
        reply=self.c.handle_text("I will arrive at six, please wait!",self.s)
        self.assertEqual(reply.outcome,ActionOutcome.WAITING_OWNER)
        pending=self.c.registry.confirmations.get(reply.confirmation_id)
        self.assertEqual(pending.preview,{'contact':'Sarah','message':'I will arrive at six, please wait!'})
        self.assertFalse(self.messages.sent)

    def test_missing_recipient_retains_literal_message(self):
        self.c.handle_text('Send a WhatsApp message saying Bring tea, and biscuits!',self.s)
        reply=self.c.handle_text('Sam Lee',self.s)
        self.assertEqual(reply.outcome,ActionOutcome.WAITING_OWNER)
        self.assertEqual(self.c.registry.confirmations.get(reply.confirmation_id).preview,
            {'contact':'Sam Lee','message':'Bring tea, and biscuits!'})
        self.assertFalse(self.messages.sent)

    def test_edit_pending_message_revokes_original_approval(self):
        original=self.c.handle_text('send hello to Sarah',self.s)
        self.assertIsNotNone(original.confirmation_id)
        edited=self.c.handle_text('Actually, change the message to Meet at seven, not six!',self.s)
        self.assertEqual(edited.outcome,ActionOutcome.WAITING_OWNER)
        self.assertNotEqual(edited.confirmation_id,original.confirmation_id)
        self.assertIsNone(self.c.registry.confirmations.get(original.confirmation_id))
        self.c.approve(original.confirmation_id,self.s,device_authenticated=True)
        self.assertFalse(self.messages.sent)
        self.assertEqual(self.c.registry.confirmations.get(edited.confirmation_id).preview['message'],
                         'Meet at seven, not six!')

    def test_editor_followup_loads_project_instead_of_launching_a_named_app(self):
        self.c.handle_text('open Antigravity',self.s)
        reply=self.c.handle_text('Now open the Voice AI project',self.s)
        self.assertEqual(reply.outcome,ActionOutcome.VERIFIED)
        self.assertTrue(any(u.result and u.result.tool_name=='app.open_project' for u in reply.updates))
        self.project_windows.assert_called()

    def test_project_question_and_folder_answer_preserve_editor(self):
        first=self.c.handle_text('Open Antigravity and open the project',self.s)
        self.assertIn('Which project',first.text)
        self.launch.assert_not_called()
        reply=self.c.handle_text('Voice AI',self.s)
        self.assertEqual(reply.outcome,ActionOutcome.VERIFIED)
        self.assertTrue(any(u.result and u.result.tool_name=='app.open_project' for u in reply.updates))

    def test_continue_unverified_project_observes_without_duplicate_launch(self):
        self.project_windows.return_value=[]
        reply=self.c.handle_text('open Antigravity and open Voice AI project',self.s)
        self.assertEqual(reply.outcome,ActionOutcome.DISPATCHED_UNVERIFIED)
        self.assertEqual(self.launch.call_count,1)
        reply=self.c.handle_text('Continue opening the project',self.s)
        self.assertEqual(reply.outcome,ActionOutcome.FAILED)
        self.assertEqual(self.launch.call_count,1)
        self.assertIn('project',reply.text.casefold())

    def test_short_continue_reconciles_editor_project_without_duplicate_launch(self):
        self.project_windows.return_value=[]
        reply=self.c.handle_text('open Antigravity and open Voice AI project',self.s)
        self.assertEqual(reply.outcome,ActionOutcome.DISPATCHED_UNVERIFIED)
        self.assertEqual(self.launch.call_count,1)
        reply=self.c.handle_text('continue',self.s)
        self.assertEqual(reply.outcome,ActionOutcome.FAILED)
        self.assertEqual(self.launch.call_count,1)

    def test_literal_politeness_is_preserved_in_a_message_slot(self):
        self.c.handle_text('send a WhatsApp message to Sarah',self.s)
        reply=self.c.handle_text('Please, bring tea and biscuits!',self.s)
        self.assertEqual(self.c.registry.confirmations.get(reply.confirmation_id).preview['message'],
                         'Please, bring tea and biscuits!')

    def test_unknown_contact_keeps_message_for_full_name_reply(self):
        first=self.c.handle_text('send a WhatsApp message to Unknown Contact saying Bring tea!',self.s)
        self.assertIsNone(first.confirmation_id)
        reply=self.c.handle_text('Sam Lee',self.s)
        self.assertEqual(self.c.registry.confirmations.get(reply.confirmation_id).preview,
                         {'contact':'Sam Lee','message':'Bring tea!'})

    def test_recipient_change_requires_new_preview_and_old_approval_cannot_send(self):
        original=self.c.handle_text('send hello to Sarah',self.s)
        edited=self.c.handle_text('Actually, send it to Sam Lee',self.s)
        self.assertEqual(edited.outcome,ActionOutcome.WAITING_OWNER)
        self.assertIsNone(self.c.registry.confirmations.get(original.confirmation_id))
        pending=self.c.registry.confirmations.get(edited.confirmation_id)
        self.assertEqual(pending.preview,{'contact':'Sam Lee','message':'hello'})
        self.c.approve(original.confirmation_id,self.s,device_authenticated=True)
        self.assertFalse(self.messages.sent)
        with self.assertRaises(PermissionError):
            self.c.registry.confirmations.approve(edited.confirmation_id,self.s,AuthMethod.VOICE)
        self.assertFalse(self.messages.sent)
        # Existing external-message policy accepts exact non-voice local UI
        # approval; sensitive actions elsewhere still require device proof.
        identity=self.c.loop.active.waiting_confirmation_id
        with patch.dict('os.environ',{'ASHER_ENABLE_LIVE_WHATSAPP':'1'}):
            self.c.approve(identity,self.s,device_authenticated=False)
            self.c.approve(identity,self.s,device_authenticated=False)
        self.assertEqual(self.messages.sent,[('Sam Lee','hello')])

    def test_incomplete_message_is_session_scoped_and_cancelled_without_send(self):
        self.c.handle_text('send a WhatsApp message to Sarah',self.s)
        other=self.c.create_owner_session()
        self.assertIsNone(self.c.handle_text('Bring tea',other).confirmation_id)
        self.c.handle_text('cancel',self.s)
        self.assertIsNone(self.c.handle_text('Bring tea',self.s).confirmation_id)
        self.assertFalse(self.messages.sent)

    def test_guest_cannot_use_message_slot_clarification(self):
        guest=self.c.create_guest_session()
        reply=self.c.handle_text('send a WhatsApp message to Sarah',guest)
        self.assertIsNone(reply.confirmation_id)
        self.assertNotIn('Sarah',reply.text)
        self.assertFalse(self.messages.prepared)

    def test_changed_active_chat_refuses_before_sending(self):
        reply=self.c.handle_text('send hello to Sarah',self.s)
        self.messages.verify_target=lambda _:False
        with patch.dict('os.environ',{'ASHER_ENABLE_LIVE_WHATSAPP':'1'}):
            result=self.c.approve(reply.confirmation_id,self.s,device_authenticated=True)
        self.assertEqual(result.outcome,ActionOutcome.FAILED)
        self.assertFalse(self.messages.sent)

    def test_failed_project_name_accepts_a_corrected_absolute_path(self):
        failed=self.c.handle_text('open Antigravity and open Missing project',self.s)
        self.assertEqual(failed.outcome,ActionOutcome.FAILED)
        self.launch.assert_not_called()
        reply=self.c.handle_text(str(self.project),self.s)
        self.assertEqual(reply.outcome,ActionOutcome.VERIFIED)

    def test_inspected_folder_is_the_referent_for_open_it_in_editor(self):
        (self.project/'README.md').write_text('Disposable voice project.',encoding='utf-8')
        inspection=self.c.handle_text('inspect my folder '+str(self.project),self.s)
        self.c.approve(inspection.confirmation_id,self.s,device_authenticated=True)
        reply=self.c.handle_text('open it in Antigravity',self.s)
        self.assertEqual(reply.outcome,ActionOutcome.VERIFIED)
        self.assertEqual(self.project_windows.call_args.args[1],self.project)

    def test_project_outside_roots_or_ambiguous_windows_are_blocked(self):
        reply=self.c.handle_text('open '+str(self.root.parent)+' in Antigravity',self.s)
        self.assertEqual(reply.outcome,ActionOutcome.FAILED)
        self.launch.assert_not_called()
        self.project_windows.return_value=[(123,456),(234,567)]
        reply=self.c.handle_text('open Voice AI in Antigravity',self.s)
        self.assertEqual(reply.outcome,ActionOutcome.FAILED)
        self.assertIn('More than one',reply.text)
        self.launch.assert_not_called()

    def test_same_project_name_in_two_approved_roots_requires_exact_path(self):
        second=self.root/'Second'
        second.mkdir()
        (second/'Voice AI').mkdir()
        self.windows.project_roots=(self.root,second)
        reply=self.c.handle_text('open Voice AI in Antigravity',self.s)
        self.assertEqual(reply.outcome,ActionOutcome.FAILED)
        self.assertIn('ambiguous',reply.text)
        self.launch.assert_not_called()

    def test_dry_run_never_launches_or_sends(self):
        self.c.config=replace(self.c.config,dry_run=True)
        reply=self.c.handle_text('open Voice AI in Antigravity',self.s)
        self.assertEqual(reply.outcome,ActionOutcome.DRY_RUN)
        self.launch.assert_not_called()
        pending=self.c.handle_text('send hello to Sarah',self.s)
        self.c.approve(pending.confirmation_id,self.s,device_authenticated=True)
        self.assertFalse(self.messages.sent)


if __name__=='__main__': unittest.main()
