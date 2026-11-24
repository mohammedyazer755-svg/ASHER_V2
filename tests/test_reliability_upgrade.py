"""Disposable controller/provider fixtures; no real messages, auth or cloud."""
from dataclasses import replace
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from asher.agent.controller import CompanionController
from asher.brain.plans import ProposedPlan
from asher.brain.tool_selection import select_tool_schemas, missing_goal_actions
from asher.config import AsherConfig
from asher.types import ActionOutcome, PlanStep, ToolCall


class GoalReliabilityTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(prefix='asher-reliability-'); self.addCleanup(temp.cleanup)
        self.c=CompanionController(replace(AsherConfig.load(temp.name),dry_run=True))
        self.addCleanup(self.c.close); self.c.planner.openai=self.c.planner.ollama=None
        self.s=self.c.create_owner_session()

    def test_goal_status_uses_real_result_and_remains_local(self):
        reply=self.c.handle_text('open Calculator',self.s)
        self.assertEqual(reply.outcome,ActionOutcome.DRY_RUN)
        summary=self.c.handle_text('what is my current task',self.s)
        self.assertIn('Calculator',summary.text)
        self.assertIn('dry_run',summary.text)
        self.assertEqual(summary.provider,'local-context')
        self.assertIn('will not be replayed',self.c.handle_text('try again',self.s).text)

    def test_task_summary_and_ambiguity_are_session_scoped(self):
        self.c.handle_text('inspect my project',self.s)
        self.assertIn('folder',self.c.handle_text('what is left',self.s).text)
        other=self.c.create_owner_session()
        self.assertNotIn('inspect my project',self.c.handle_text('what is left',other).text)
        self.c.handle_text('new conversation',self.s)
        self.assertIn('Which unfinished task',self.c.handle_text('continue',self.s).text)

    def test_incomplete_compound_plan_never_executes_first_action(self):
        partial=ProposedPlan('Open and send', (PlanStep(ToolCall('app.open',{'app_name':'Calculator'}),'Open'),))
        with patch.object(self.c.planner,'plan',return_value=partial), patch.object(self.c.loop,'start') as start:
            reply=self.c.handle_text('open Calculator and send a message',self.s)
        start.assert_not_called()
        self.assertIn('incomplete',reply.text)
        self.assertIn('blocked',self.c.handle_text('what is my current task',self.s).text)

    def test_durable_checkpoint_status_does_not_replay_after_restart(self):
        self.c.handle_text('what time is it',self.s)
        fresh=CompanionController(self.c.config);self.addCleanup(fresh.close)
        fresh.planner.openai=fresh.planner.ollama=None
        s=fresh.create_owner_session()
        with patch.object(fresh.loop,'start') as start:
            result=fresh.handle_text('show my saved tasks',s)
        start.assert_not_called()
        self.assertIn('system.local_time',result.text)
        self.assertIn('No saved action was replayed',result.text)

    def test_status_or_continue_does_not_cancel_or_approve_pending_action(self):
        original=self.c.handle_text('remember that editor is Notepad',self.s)
        self.assertIsNotNone(original.confirmation_id)
        active=self.c.loop.active
        self.c.handle_text('what is my current task',self.s)
        reply=self.c.handle_text('continue',self.s)
        self.assertIs(self.c.loop.active,active)
        self.assertFalse(active.token.cancelled)
        self.assertEqual(reply.confirmation_id,original.confirmation_id)
        self.assertIsNotNone(self.c.registry.confirmations.get(original.confirmation_id))
        self.assertIn('does not approve',reply.text)
        self.assertFalse(self.c.memory_store.list(self.s.actor,owner_id=self.s.actor.user_id))
        # A genuinely new goal still revokes that approval.
        self.c.handle_text('open Calculator',self.s)
        self.assertIsNone(self.c.registry.confirmations.get(original.confirmation_id))

    def test_desktop_status_and_continue_reuse_exact_original_request(self):
        from asher.ui.companion_adapter import CompanionDesktopController
        from tests.test_voice_reliability import SilentTTS
        adapter=CompanionDesktopController(self.c,tts=SilentTTS());self.addCleanup(adapter.close)
        with patch.object(adapter,'_speak_reply'):
            adapter.submit_text('remember that editor is Notepad')
            original=adapter.pending_action();active=self.c.loop.active;context=self.c._requests.latest
            for text in ('what is my current task','continue','why did that fail'):
                adapter.submit_text(text)
                self.assertIs(self.c.loop.active,active)
                self.assertIs(self.c._requests.latest,context)
                self.assertIs(adapter._requests.latest,context)
                self.assertFalse(context.cancellation.cancelled)
                self.assertEqual(adapter.pending_action().confirmation_id,original.confirmation_id)
            adapter.submit_text('open Calculator')
            self.assertIsNone(self.c.registry.confirmations.get(original.confirmation_id))

    def test_other_session_cannot_adopt_task_context_or_cancel_it(self):
        self.c.handle_text('remember that editor is Notepad',self.s)
        active=self.c.loop.active;other=self.c.create_owner_session()
        with self.assertRaises(PermissionError):self.c.existing_task_context('continue',other)
        self.assertFalse(active.token.cancelled)

    def test_spoken_correction_is_fresh_command_and_preserves_payload(self):
        self.assertEqual(self.c.handle_text('No, I said open Calculator',self.s).outcome,ActionOutcome.DRY_RUN)
        plan=self.c.planner.deterministic.plan('No, I said send a WhatsApp message to Sarah saying No, I said stop!')
        self.assertEqual(plan.steps[-1].call.arguments['message'],'No, I said stop!')

    def test_coverage_checks_accept_complete_actions_without_granting_approval(self):
        steps=[PlanStep(ToolCall('app.open_project',{'app_name':'Antigravity','project':'Voice AI'}),'Open')]
        self.assertFalse(missing_goal_actions('open Antigravity and open Voice AI project',steps))
        self.assertTrue(missing_goal_actions('open the browser and fill the form',steps))
        self.assertFalse(missing_goal_actions('send a message saying open folder and delete files',steps))

    def test_reviewed_correction_is_used_only_locally_and_stops_after_delete(self):
        from tests.test_conversation_continuity import FixtureAuth, RecordingProvider
        c=CompanionController(replace(self.c.config,dry_run=False),strong_authenticator=FixtureAuth())
        self.addCleanup(c.close);s=c.create_owner_session();c.planner.ollama=RecordingProvider(True);c.planner.openai=None
        def command(text):
            reply=c.handle_text(text,s)
            return c.approve(reply.confirmation_id,s,device_authenticated=True) if reply.confirmation_id else reply
        command('experience learning on')
        c.handle_text('Explain plant care',s)
        row=c.personal.store.experiences(s.actor)[0]
        command('correct learning '+row['id']+': Give one concise watering reminder.')
        c.handle_text('new conversation',s)
        c.handle_text('Explain plant care',s)
        context=c.planner.ollama.calls[-1][1]['context']
        self.assertEqual(context['local_corrections'][0]['value'],'Give one concise watering reminder.')
        from asher.brain.routing import safe_context
        self.assertNotIn('local_corrections',safe_context(context,local=False))
        other=c.create_owner_session();c.select_project(other,'other')
        self.assertFalse(c.personal.corrections(other,'Explain plant care'))
        command('delete learning '+row['id'])
        self.assertFalse(c.personal.corrections(s,'Explain plant care'))

    def test_empty_ptt_decode_is_status_only_not_a_new_conversation_turn(self):
        from asher.voice.runtime import VoiceRuntime
        from asher.voice.capture import CapturedTurn
        from asher.voice.pipeline import VoicePipelineResult, PipelineStatus
        from asher.voice.types import TranscriptResult
        from tests.test_voice_reliability import SilentTTS
        events=[];runtime=VoiceRuntime(self.c,transcriber=object(),tts=SilentTTS(),on_event=events.append)
        result=VoicePipelineResult(PipelineStatus.NO_SPEECH,TranscriptResult('',''))
        with patch.object(runtime,'_capture_push_to_talk',return_value=CapturedTurn(b'\0\0'*320,16000,1,True,False,finalized=True)), \
             patch.object(runtime,'_authenticate_speaker',return_value=self.s),patch.object(runtime,'_transcribe_turn',return_value=result), \
             patch.object(self.c,'handle_text') as handler:
            runtime._run_push_to_talk(iter(()))
        handler.assert_not_called()
        self.assertEqual([event.kind for event in events],['no_speech'])


class ToolSelectionTests(unittest.TestCase):
    def schema(self,name,description=''):
        return {'name':name,'description':description,'parameters':{'type':'object','properties':{}}}

    def test_relevant_tail_tool_survives_budget_and_registration_order(self):
        schemas=[self.schema('system.'+str(i),'time '*100) for i in range(100)]
        target=self.schema('app.open_project','Open the requested project folder in its editor')
        result=select_tool_schemas('open the project in Antigravity',schemas+[target],budget=1200)
        self.assertIn(target,result)
        self.assertLessEqual(len(json.dumps(result,ensure_ascii=True)),1200)

    def test_compound_request_keeps_both_domains_and_hidden_tools_absent(self):
        schemas=[self.schema('app.open','Open an app'),self.schema('whatsapp.send','Send a message')]
        result=select_tool_schemas('open an app and send a WhatsApp message',schemas)
        self.assertEqual({s['name'] for s in result},{'app.open','whatsapp.send'})
        self.assertNotIn('shell.execute',str(result))
        self.assertFalse(select_tool_schemas('Explain the water cycle',schemas))

    def test_provider_failure_codes_never_return_raw_exception_text(self):
        from asher.brain.providers import provider_failure_kind,ProviderError
        for status,expected in [(429,'quota_or_rate_limit'),(503,'service_unavailable'),(401,'authentication_or_access')]:
            cause=RuntimeError('password=synthetic-only');cause.status_code=status
            error=ProviderError('wrapped');error.__cause__=cause
            self.assertEqual(provider_failure_kind(error),expected)
        self.assertEqual(provider_failure_kind(TimeoutError('synthetic')),'timeout')

    def test_public_deck_has_one_hundred_unique_bounded_scenarios(self):
        from scripts.benchmark_personal_reliability import CASES
        self.assertEqual(len(CASES),100)
        # Identical words under guest/expired authority are distinct security
        # scenarios; do not drop those cases to inflate wording diversity.
        self.assertEqual(len({json.dumps(row,sort_keys=True,ensure_ascii=True) for row in CASES}),100)
        self.assertTrue(all(1<=len(row['turns'])<=3 for row in CASES))


class OrbEnvelopeTests(unittest.TestCase):
    def test_actual_javascript_smooths_spikes_and_bounds_state_brightness(self):
        node=shutil.which('node')
        if not node:self.skipTest('Node is unavailable; run the Windows WebGL fixture separately.')
        source=Path('asher/ui/web_orb/motion.js').resolve()
        script="""
import {readFileSync} from 'node:fs';
import assert from 'node:assert/strict';
const mod=await import('data:text/javascript;base64,'+Buffer.from(readFileSync(process.argv[1],'utf8')).toString('base64'));
const envelope=mod.createPresentationEnvelope();
let prior=0, maxJump=0;
for(let i=0;i<600;i++) {
 const result=envelope.advance('speaking',i%2,1/60);
 maxJump=Math.max(maxJump,Math.abs(result.level-prior));prior=result.level;
 assert(result.bloom>=.45 && result.bloom<=.62);
 assert(result.coreScale>=1 && result.coreScale<=1.06);
 assert(result.coreOpacity<=.205);
}
assert(maxJump<.08);
for(let i=0;i<200;i++)prior=envelope.advance('idle',1,1/60).level;
assert(prior<.00001);
assert(Number.isFinite(envelope.advance('error',NaN,NaN).level));
console.log(JSON.stringify({maxJump,passed:true}));
"""
        result=subprocess.run([node,'--input-type=module','-e',script,str(source)],capture_output=True,text=True,timeout=20)
        self.assertEqual(result.returncode,0,result.stderr)
        self.assertTrue(json.loads(result.stdout)['passed'])


if __name__=='__main__':unittest.main()
