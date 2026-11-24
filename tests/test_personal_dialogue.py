"""Public identity/project fixtures, with providers deliberately unavailable."""
from dataclasses import replace
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

from asher.agent.controller import CompanionController
from asher.config import AsherConfig
from tests.test_conversation_continuity import FixtureAuth
from asher.types import ActionOutcome


class PersonalDialogueTests(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory(prefix='asher-dialogue-');self.addCleanup(root.cleanup)
        self.root=Path(root.name)
        self.config=replace(AsherConfig.load(self.root),dry_run=False)
        self.c=CompanionController(self.config,strong_authenticator=FixtureAuth());self.addCleanup(self.c.close)
        self.c.planner.openai=self.c.planner.ollama=None
        self.s=self.c.create_owner_session()

    def test_supplied_name_is_acknowledged_and_recalled_without_any_model(self):
        with patch.object(self.c.planner,'plan',side_effect=AssertionError('Name must remain local')):
            reply=self.c.handle_text('my name is Yazer',self.s)
            self.assertIn('Yazer',reply.text)
            self.assertIn('conversation',reply.text)
            for query in ('Do you know my name','do u know my name','Do you know who I am'):
                self.assertIn('Yazer',self.c.handle_text(query,self.s).text)
        self.assertFalse(self.c.personal.profiles(self.s))

    def test_current_project_question_is_local_and_does_not_invent_editor_work(self):
        with patch.object(self.c.planner,'plan',side_effect=AssertionError('Project status must remain local')):
            reply=self.c.handle_text('check what current project the work is being done currently',self.s)
        self.assertIn('No active project',reply.text)
        self.assertNotIn('model is unavailable',reply.text)

    def test_name_correction_survives_turn_eviction_but_not_clear_or_scope_switch(self):
        c,s=self.c,self.s
        c.handle_text('my name is Public',s)
        c.handle_text('No, my name is Yazer.',s)
        for i in range(30):c.working_memory.append(s.session_id,'user','Public fixture '+str(i))
        self.assertIn('Yazer',c.handle_text('what is my name',s).text)
        c.select_project(s,'other')
        self.assertNotIn('Yazer',c.handle_text('what is my name',s).text)
        c.select_project(s,'')
        self.assertIn('Yazer',c.handle_text('what is my name',s).text)
        c.handle_text('new conversation',s)
        self.assertNotIn('Yazer',c.handle_text('what is my name',s).text)

    def test_approved_name_is_read_locally_after_restart_and_deletion(self):
        c,s=self.c,self.s
        pending=c.handle_text('remember my name is Yazer',s)
        self.assertIsNotNone(pending.confirmation_id)
        self.assertNotIn('Yazer',c.handle_text('what is my name',s).text)
        saved=c.approve(pending.confirmation_id,s,device_authenticated=True)
        self.assertEqual(saved.outcome,ActionOutcome.VERIFIED)
        c.close()
        fresh=CompanionController(self.config,strong_authenticator=FixtureAuth());self.addCleanup(fresh.close)
        fresh.planner.openai=fresh.planner.ollama=None;owner=fresh.create_owner_session()
        with patch.object(fresh.planner,'plan',side_effect=AssertionError('Saved names stay local')):
            self.assertIn('Yazer',fresh.handle_text('do you know my name',owner).text)
        remove=fresh.handle_text('delete my profile name',owner)
        self.assertEqual(fresh.approve(remove.confirmation_id,owner,device_authenticated=True).outcome,ActionOutcome.VERIFIED)
        self.assertNotIn('Yazer',fresh.handle_text('what is my name',owner).text)

    def test_identity_is_not_authentication_and_guest_cannot_read_owner_profile(self):
        c,s=self.c,self.s
        pending=c.handle_text('call me PrivateOwner',s)
        c.approve(pending.confirmation_id,s,device_authenticated=True)
        guest=c.create_guest_session()
        self.assertNotIn('PrivateOwner',c.handle_text('what is my name',guest).text)
        c.handle_text('my name is Yazer',guest)
        self.assertIn('Yazer',c.handle_text('what is my name',guest).text)
        self.assertEqual(guest.actor.role.value,'guest')
        c.sessions.invalidate(guest.session_id)
        self.assertNotIn('Yazer',c.handle_text('what is my name',guest).text)

    def test_invalid_compound_name_neither_executes_nor_reaches_a_provider(self):
        with patch.object(self.c.planner,'plan',side_effect=AssertionError('Private statement stays local')):
            answer=self.c.handle_text('my name is Yazer and open Calculator',self.s)
        self.assertIn('separate message',answer.text);self.assertFalse(answer.updates)
        self.assertNotIn('Yazer',self.c.handle_text('what is my name',self.s).text)

    def test_readonly_name_and_project_queries_preserve_existing_approval(self):
        c,s=self.c,self.s
        pending=c.handle_text('remember that colour is blue',s);active=c.loop.active
        for text in ('do you know my name','what is the current project'):
            c.handle_text(text,s)
            self.assertIs(c.loop.active,active);self.assertFalse(active.token.cancelled)
            self.assertIsNotNone(c.registry.confirmations.get(pending.confirmation_id))

    def test_selected_scope_and_requested_editor_target_are_labelled_not_inferred_live(self):
        from asher.brain.plans import ProposedPlan
        from asher.types import PlanStep,ToolCall
        c,s=self.c,self.s;c.select_project(s,'plants')
        plan=ProposedPlan('Open public project',(PlanStep(ToolCall('app.open_project',{'app_name':'Notepad','project':'PublicDemo'}),'open'),))
        c.goal_dialogue.note_plan(s.session_id,'plants',plan)
        answer=c.handle_text('what project are we working on',s)
        self.assertIn('plants',answer.text);self.assertIn('PublicDemo',answer.text)
        self.assertIn('not establish',answer.text)
        other=c.create_owner_session()
        self.assertNotIn('PublicDemo',c.handle_text('what project are we working on',other).text)

    def test_error_codes_distinguish_bad_response_missing_model_and_connection(self):
        import urllib.error
        from asher.brain.providers import ProviderError,provider_failure_kind
        self.assertEqual(provider_failure_kind(ProviderError('fixture',kind='invalid_response')),'invalid_response')
        self.assertEqual(provider_failure_kind(ProviderError('fixture',kind='model_unavailable')),'model_unavailable')
        self.assertEqual(provider_failure_kind(urllib.error.URLError(ConnectionRefusedError())),'service_unavailable')
        self.assertEqual(provider_failure_kind(urllib.error.HTTPError('http://localhost',400,'fixture',None,None)),'invalid_response')

    def test_unknown_name_and_unselected_project_do_not_need_a_model(self):
        with patch.object(self.c.planner,'plan',side_effect=AssertionError('No model for local facts')):
            self.assertIn("don't have a name",self.c.handle_text('do you know who I am',self.s).text)
            self.assertIn('No active project',self.c.handle_text('what project is active',self.s).text)

    def test_desktop_offers_start_service_only_for_connection_failure_not_bad_json(self):
        from types import SimpleNamespace
        from asher.brain.providers import ProviderError
        from asher.ui.companion_adapter import CompanionDesktopController
        from asher.voice.tts import TTSManager
        from tests.test_tts import RecordingProvider
        tts=TTSManager();tts.register_provider('sapi',RecordingProvider());self.addCleanup(tts.close,wait=True)
        adapter=CompanionDesktopController(self.c,tts=tts);self.addCleanup(adapter.close)
        provider=SimpleNamespace(name='ollama',offline=True,model='fixture',plan=Mock())
        self.c.planner.ollama=provider
        provider.plan.side_effect=ProviderError('synthetic invalid response',kind='invalid_response')
        invalid=adapter.submit_text('Explain a public fixture')
        self.assertEqual(invalid.error_code,'')
        self.assertNotIn('local model is unavailable',invalid.message)
        provider.plan.side_effect=ProviderError('synthetic connection failure',kind='service_unavailable')
        disconnected=adapter.submit_text('Explain a different public fixture')
        self.assertEqual(disconnected.error_code,'ollama_unavailable')

    def test_session_name_is_local_reasoning_data_not_cloud_context(self):
        from asher.brain.routing import safe_context
        from tests.test_conversation_continuity import RecordingProvider
        c,s=self.c,self.s
        c.handle_text('my name is Yazer',s)
        provider=RecordingProvider(True);c.planner.ollama=provider
        c.handle_text('Explain a public example',s)
        context=provider.calls[-1][1]['context']
        self.assertIn('Yazer',str(context['local_profile']))
        self.assertNotIn('local_profile',safe_context(context,local=False))

    def test_ephemeral_name_budget_evicts_with_its_conversation(self):
        from asher.memory.working import WorkingMemory
        memory=WorkingMemory()
        memory.remember_name('first','Public')
        for i in range(128):memory.remember_name('session-'+str(i),'Another')
        self.assertEqual(memory.stated_name('first'),'')
        self.assertEqual(len(memory._names),128)

    def test_tamil_name_with_combining_marks_remains_a_local_statement(self):
        with patch.object(self.c.planner,'plan',side_effect=AssertionError('Tamil names stay local')):
            self.assertIn('யாசர்',self.c.handle_text('என் பெயர் யாசர்',self.s).text)
            self.assertIn('யாசர்',self.c.handle_text('என் பெயர் என்ன',self.s).text)


if __name__=='__main__':unittest.main()
