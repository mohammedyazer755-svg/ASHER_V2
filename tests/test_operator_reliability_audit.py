"""Everyday request regressions: fake devices/providers and disposable memory only."""
import tempfile
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock, patch

from asher.agent.controller import CompanionController
from asher.agent.loop import ExecutionUpdate
from asher.brain.deterministic import ContactResolver, DeterministicPlanner
from asher.brain.plans import ProposedPlan, validate_plan_payload, PlanValidationError
from asher.brain.routing import ReasoningPolicy, ReasoningRoute
from asher.config import AsherConfig
from asher.core.cancellation import CancellationToken, CancelledError
from asher.tools.registry import ToolContext
from asher.tools.system import SystemTools
from asher.types import ActionOutcome, PlanStep, ToolCall
from asher.voice.pipeline import PipelineStatus, VoicePipelineResult
from asher.voice.runtime import VoiceRuntime
from asher.voice.types import TranscriptResult
from tests.test_voice_reliability import SilentTTS


class EverydayRequestTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix='asher-operator-audit-')
        self.addCleanup(directory.cleanup)
        self.c = CompanionController(AsherConfig.load(directory.name),
            contact_resolver=ContactResolver(('Sara','Sarah')))
        self.c.planner.ollama = self.c.planner.openai = None
        self.addCleanup(self.c.close)
        self.s = self.c.create_owner_session()

    def test_polite_invocation_uses_local_tools_and_preserves_message_payload(self):
        p = self.c.planner.deterministic
        for text in ('Please open Calculator', 'Asher, open Calculator',
                     'Hey Asher, could you please open Calculator?'):
            with self.subTest(text=text):
                plan = p.plan(text)
                self.assertIsNotNone(plan)
                self.assertEqual(plan.steps[0].call.tool_name, 'app.open')
        plan = p.plan('Please send a WhatsApp message to Sarah saying Please, do not open Calculator!')
        self.assertEqual(plan.steps[-1].call.arguments['message'], 'Please, do not open Calculator!')

    def test_polite_stop_is_a_real_control_not_model_conversation(self):
        with patch.object(self.c.loop, 'cancel', wraps=self.c.loop.cancel) as cancel:
            reply = self.c.handle_text('Asher, please stop.', self.s)
        cancel.assert_called_once()
        self.assertIn('Cancelled',reply.text)

    def test_politeness_does_not_strip_negation_or_execute_quoted_commands(self):
        for text in ("Please don't open Calculator", 'Asher, do not close Notepad',
                     '"Please open Calculator" is an example', 'Can you explain how to open Calculator?'):
            plan = self.c.planner.deterministic.plan(text)
            self.assertTrue(plan is None or not plan.steps)

    def test_compound_app_requests_do_not_collapse_to_a_greedy_single_target(self):
        p = self.c.planner.deterministic
        for text in ('close Notepad and pay my rent', 'focus Calculator then solve world peace'):
            with self.subTest(text=text):
                plan = p.plan(text)
                self.assertTrue(plan is None or not plan.steps)
        valid = p.plan('close Notepad and open Calculator')
        self.assertEqual([s.call.tool_name for s in valid.steps], ['app.close','app.open'])

    def test_compound_plan_respects_existing_eight_step_budget(self):
        plan = self.c.planner.deterministic.plan(' and '.join(['open Calculator']*9))
        self.assertTrue(plan is None or not plan.steps)

    def test_exact_volume_does_not_require_a_model_or_silently_clamp(self):
        p = self.c.planner.deterministic
        plan = p.plan('Please set the volume to 30 percent')
        self.assertIsNotNone(plan)
        self.assertEqual(plan.steps[0].call.arguments, {'percent':30})
        rejected = p.plan('set volume to 130%')
        self.assertFalse(rejected.steps)
        self.assertIn('100',rejected.response)

    def test_contact_choice_resumes_original_message_with_a_fresh_preview(self):
        first = self.c.handle_text('send a WhatsApp message to Sarra saying Hello, please bring tea!',self.s)
        self.assertIn('Which contact',first.text)
        with patch.object(self.c.planner, 'plan', wraps=self.c.planner.plan) as model:
            reply = self.c.handle_text('Sarah',self.s)
        model.assert_not_called()
        self.assertIsNotNone(reply.confirmation_id)
        steps = self.c.loop.active.plan.steps
        self.assertEqual(steps[-1].call.tool_name,'whatsapp.send')
        self.assertEqual(steps[-1].call.arguments, {'contact':'Sarah','message':'Hello, please bring tea!'})

    def test_spoken_style_folder_name_punctuation_retains_inspection_goal(self):
        folder = self.c.config.runtime.root/'Fixture Project'
        folder.mkdir()
        self.c.handle_text('Please inspect my project',self.s)
        reply = self.c.handle_text('Fixture Project.',self.s)
        self.assertIsNotNone(reply.confirmation_id)
        step = self.c.loop.active.plan.steps[0]
        self.assertEqual(step.call.tool_name,'files.inspect_project')
        self.assertEqual(step.call.arguments['path'],str(folder))

    def test_cancel_or_project_switch_cannot_revive_an_old_message(self):
        self.c.handle_text('send hello to Sarra',self.s)
        self.c.handle_text('cancel',self.s)
        self.assertFalse(self.c.handle_text('Sarah',self.s).updates)
        self.c.handle_text('send hello to Sarra',self.s)
        self.c.handle_text('use project beta',self.s)
        self.assertFalse(self.c.handle_text('Sarah',self.s).updates)

    def test_contact_reply_ordinal_is_bounded_and_guest_cannot_read_choices(self):
        self.c.handle_text('send hello to Sarra',self.s)
        with patch.object(self.c.planner,'plan') as model:
            reply = self.c.handle_text('the third one',self.s)
        model.assert_not_called()
        self.assertFalse(reply.updates)
        reply = self.c.handle_text('the second one',self.s)
        self.assertIsNotNone(reply.confirmation_id)
        self.assertEqual(self.c.loop.active.plan.steps[-1].call.arguments['contact'],'Sarah')
        self.c.handle_text('cancel',self.s)
        guest = self.c.create_guest_session()
        reply = self.c.handle_text('send hello to Sarra',guest)
        self.assertNotIn('Sara',reply.text)
        self.assertNotIn('Sarah',reply.text)
        self.assertIn('Authenticate',reply.text)
        self.assertIsNone(reply.confirmation_id)

    def test_contact_choice_is_session_bound_and_not_model_supplied(self):
        self.c.handle_text('send hello to Sarra',self.s)
        fresh = self.c.create_owner_session()
        self.assertFalse(self.c.handle_text('Sarah',fresh).updates)
        with self.assertRaises(PlanValidationError):
            validate_plan_payload({'goal':'x','response':'x','steps':[],
                                   'clarification':{'tool':'arbitrary.tool'}},
                                  self.c.registry,provider='fixture',offline=True)

    def test_pause_clears_unapproved_contact_choice(self):
        self.c.handle_text('send hello to Sarra',self.s)
        self.c.handle_text('pause',self.s)
        self.assertFalse(self.c.handle_text('Sarah',self.s).updates)

    def test_denied_or_partly_failed_memory_search_does_not_leak_or_mask_failure(self):
        self.c.memory_store.put(self.s.actor, owner_id=self.s.actor.user_id,
            memory_type='preference_routine',key='project color',value='SYNTHETIC_MEMORY_VALUE',
            source='fixture',consented=True,confirmed=True)
        steps = (PlanStep(ToolCall('memory.search',{'query':'project color'}),'Recall'),
                 PlanStep(ToolCall('forbidden.fixture',{}),'Denied fixture'))
        with patch.object(self.c.planner,'plan',return_value=ProposedPlan('fixture',steps)):
            reply = self.c.handle_text('recall then forbidden fixture',self.s)
        self.assertEqual(reply.outcome,ActionOutcome.FAILED)
        self.assertNotIn('SYNTHETIC_MEMORY_VALUE',reply.text)
        with patch.object(self.c.planner,'plan',return_value=ProposedPlan('fixture',steps[:1])), \
             patch.object(self.c.loop,'start',return_value=[ExecutionUpdate('denied','Fixture denied')]):
            reply = self.c.handle_text('recall denied fixture',self.s)
        self.assertEqual(reply.text,'Fixture denied')

    def test_model_status_reports_policy_and_actual_last_route_without_a_model(self):
        self.c.planner.policy = ReasoningPolicy(mode='cloud_first',cloud_approved=True)
        self.c.planner.online_enabled = True
        self.c.planner.last_route = ReasoningRoute('ollama','fixture-qwen',True,'used')
        with patch.object(self.c.planner,'plan') as model:
            reply = self.c.handle_text('Which model are you using?',self.s)
        model.assert_not_called()
        self.assertIn('cloud_first',reply.text)
        self.assertIn('fixture-qwen',reply.text)
        self.assertNotIn('connected',reply.text.casefold())

    def test_memory_display_uses_only_record_ids_returned_by_the_authorized_search(self):
        original = self.c.memory_store.put(self.s.actor,owner_id=self.s.actor.user_id,
            memory_type='preference_routine',key='project color',value='ORIGINAL_VALUE',
            source='fixture',consented=True,confirmed=True)
        run = self.c.loop.start
        def run_then_new_record(*args,**kwargs):
            updates = run(*args,**kwargs)
            self.c.memory_store.put(self.s.actor,owner_id=self.s.actor.user_id,
                memory_type='preference_routine',key='project color alternative',value='NEW_VALUE',
                source='fixture',consented=True,confirmed=True)
            return updates
        with patch.object(self.c.loop,'start',side_effect=run_then_new_record):
            reply = self.c.handle_text('recall project color',self.s)
        self.assertIn('ORIGINAL_VALUE',reply.text)
        self.assertNotIn('NEW_VALUE',reply.text)
        self.assertEqual([r['memory_id'] for r in reply.memory_refs],[original.memory_id])

    def test_empty_active_speech_is_quiet_and_rejection_never_extends_deadline(self):
        for status in (PipelineStatus.NO_SPEECH, PipelineStatus.LOW_CONFIDENCE):
            now, deadlines, events = [0.], [], []
            runtime = VoiceRuntime(self.c, transcriber=object(), tts=SilentTTS(),
                backend=SimpleNamespace(frames=lambda _: iter(())),clock=lambda:now[0],
                active_window_seconds=10, on_event=events.append)
            runtime._wake_word_binding_override = SimpleNamespace(active_artifact=False,
                verify=lambda *args:(True,1.,'fixture'))
            runtime._authenticate_speaker = Mock(return_value=self.s)
            runtime._speak = Mock()
            wake = TranscriptResult('Hey Asher','Hey Asher',acoustic_confidence=.99)
            rejected = TranscriptResult('' if status is PipelineStatus.NO_SPEECH else 'uncertain',
                                       '' if status is PipelineStatus.NO_SPEECH else 'uncertain')
            runtime._transcribe_turn = Mock(side_effect=[
                VoicePipelineResult(PipelineStatus.ACCEPTED,wake,'Hey Asher'),
                VoicePipelineResult(status,rejected,clarification='Please repeat fixture')])
            def capture(*args,**kwargs):
                deadlines.append(kwargs.get('deadline'))
                now[0] += 1.
                if len(deadlines) == 3:
                    runtime._stop.cancel()
                    return None
                return SimpleNamespace(pcm16=b'fixture',sample_rate=16000)
            runtime._capture_trigger = capture
            runtime._run_stream()
            self.assertEqual(deadlines[1],deadlines[2])
            if status is PipelineStatus.NO_SPEECH:
                self.assertFalse(any(e.kind=='clarification' for e in events))


class AudioDesiredStateTests(unittest.TestCase):
    def test_dry_run_and_denial_do_not_open_audio_endpoint(self):
        with tempfile.TemporaryDirectory() as root:
            c = CompanionController(replace(AsherConfig.load(root),dry_run=True))
            try:
                with patch('asher.tools.system.WindowsCoreAudioEndpoint') as endpoint:
                    reply = c.handle_text('unmute',c.create_owner_session())
                    self.assertEqual(reply.outcome,ActionOutcome.DRY_RUN)
                    reply = c.handle_text('unmute',c.create_guest_session())
                    self.assertEqual(reply.outcome,ActionOutcome.FAILED)
                endpoint.assert_not_called()
            finally:
                c.close()

    def test_cancel_after_read_prevents_mutation_and_failed_readback_is_not_verified(self):
        token = CancellationToken()
        writes = Mock()
        class Endpoint:
            def __enter__(self): return self
            def __exit__(self,*args): pass
            def read(self):
                token.cancel()
                return SimpleNamespace(volume=.3,muted=True)
            set_muted = writes
        with tempfile.TemporaryDirectory() as root:
            tools = SystemTools(root,audio_endpoint_factory=Endpoint)
            context = ToolContext(None,token,False,metadata={'call_id':'fixture','tool_name':'system.set_mute'})
            with self.assertRaises(CancelledError): tools._set_mute(context,False)
            writes.assert_not_called()
            token = CancellationToken()
            Endpoint.read = lambda _: SimpleNamespace(volume=.3,muted=True)
            context = replace(context,cancellation=token)
            result = tools._set_mute(context,False)
            self.assertFalse(result.success)
            self.assertEqual(result.error_code,'mute_unverified')

    def test_mute_and_unmute_are_idempotent_and_independently_verified(self):
        for initial in (True,False):
            state = {'muted':initial}
            class Endpoint:
                def __enter__(self): return self
                def __exit__(self,*args): pass
                def read(self): return SimpleNamespace(volume=.35,muted=state['muted'])
                def set_muted(self,value): state['muted']=value
            with tempfile.TemporaryDirectory() as root:
                c = CompanionController(replace(AsherConfig.load(root),dry_run=False))
                try:
                    session = c.create_owner_session()
                    with patch('asher.tools.system.WindowsCoreAudioEndpoint',Endpoint):
                        for command,expected in (('unmute',False),('unmute',False),('mute',True),('mute',True)):
                            reply = c.handle_text(command,session)
                            self.assertEqual(state['muted'],expected)
                            self.assertEqual(reply.outcome,ActionOutcome.VERIFIED)
                finally:
                    c.close()


if __name__=='__main__':
    unittest.main()
