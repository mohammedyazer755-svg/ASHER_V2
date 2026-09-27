"""Release regressions: public clock, playback isolation, integrity and 3D assets."""
import json
import math
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from asher.voice.playback import PlaybackMeter
from asher.voice.streaming_wake import validate_deployment, sha256
from asher.voice.tts import SapiSpeechProvider, VoiceProfile, TTSManager
from asher.brain.deterministic import DeterministicPlanner
from asher.tools.system import SystemTools
from asher.tools.registry import ToolContext
from asher.core.cancellation import CancellationToken
from asher.security.policy import PolicyEngine, ToolPolicy
from asher.types import RiskLevel

class ReleaseTests(unittest.TestCase):
    def test_clock_is_routed_deterministically(self):
        for text in ('What time is it?', 'What is the date today?', 'current time', "what's the time"):
            plan=DeterministicPlanner().plan(text)
            self.assertIsNotNone(plan,text)
            self.assertIn('system.local_time',repr(plan))

    def test_clock_reads_real_timezone_and_is_public(self):
        definition=next(d for d in SystemTools('.').definitions() if d.name=='system.local_time')
        self.assertEqual(definition.policy.risk,RiskLevel.CONVERSATION)
        result=definition.handler({},ToolContext(None,CancellationToken(),False,{'call_id':'clock-test','tool_name':definition.name}))
        self.assertTrue(result.success)
        self.assertIn('It is ',result.message)
        self.assertIn('iso8601',repr(result.evidence))

    def test_playback_is_zero_until_real_event_and_expires(self):
        now=[10.0];meter=PlaybackMeter(lambda:now[0])
        self.assertEqual(meter.level,0)
        meter.word('hello');self.assertGreater(meter.level,0)
        now[0]+=1;self.assertEqual(meter.level,0)
        meter.word('hello');meter.reset();self.assertEqual(meter.level,0)

    def test_male_voice_does_not_match_female_substring(self):
        class Engine:
            def getProperty(self,key):
                return [type('V',(),{'id':'f','name':'Female','gender':'female'})(),type('V',(),{'id':'m','name':'Male','gender':'male'})()]
        self.assertEqual(SapiSpeechProvider._select_voice(Engine(),VoiceProfile('m','Male','sapi',gender_hint='male')),'m')

    def test_sapi_word_callback_drives_meter_and_completion_closes(self):
        meter=PlaybackMeter();levels=[]
        class Engine:
            def __init__(self):self.callbacks={}
            def connect(self,name,fn):self.callbacks[name]=fn;return name
            def disconnect(self,name):pass
            def getProperty(self,name):return []
            def setProperty(self,*args):pass
            def say(self,text):pass
            def stop(self):pass
            def runAndWait(self):
                self.callbacks['started-word']('u',0,5);levels.append(meter.level)
                self.callbacks['finished-utterance']('u',True)
        provider=SapiSpeechProvider(Engine);provider.set_playback_meter(meter)
        provider.speak('hello',VoiceProfile('m','M','sapi'),threading.Event())
        self.assertGreater(levels[0],0);self.assertEqual(meter.level,0)

    def make_deployment(self,root):
        checkpoint=root/'model.pt';checkpoint.write_bytes(b'test-only')
        dataset=root/'dataset.json';dataset.write_text('[]')
        report={'checkpoint_sha256':sha256(checkpoint),'dataset_sha256':sha256(dataset),'deployment_ready':True,
                'threshold':.85,'validation_metrics':{'recall':.94,'false_positive_rate':.01},
                'test_metrics':{'recall':.92,'false_positive_rate':.01},
                'continuous':{'hours':2,'false_activations_per_hour':.5}}
        evaluation=root/'evaluation.json';evaluation.write_text(json.dumps(report))
        manifest={'schema_version':1,'phrase':'Hey Asher'}
        for key,p in [('checkpoint',checkpoint),('dataset',dataset),('evaluation',evaluation)]:manifest[key]={'path':p.name,'sha256':sha256(p)}
        target=root/'runtime.json';target.write_text(json.dumps(manifest))
        return target,checkpoint,evaluation

    def test_deployment_rejects_changed_checkpoint(self):
        with tempfile.TemporaryDirectory() as directory:
            target,checkpoint,_=self.make_deployment(Path(directory))
            validate_deployment(target)
            checkpoint.write_bytes(b'changed')
            with self.assertRaises(ValueError):validate_deployment(target)

    def test_deployment_rejects_nan_or_poor_evaluation(self):
        for bad in (float('nan'),.30):
            with tempfile.TemporaryDirectory() as directory:
                target,_,evaluation=self.make_deployment(Path(directory))
                report=json.loads(evaluation.read_text());report['test_metrics']['false_positive_rate']=bad;evaluation.write_text(json.dumps(report))
                manifest=json.loads(target.read_text());manifest['evaluation']['sha256']=sha256(evaluation);target.write_text(json.dumps(manifest))
                with self.assertRaises(ValueError):validate_deployment(target)

    def test_3d_relative_imports_resolve(self):
        import re
        root=Path(__file__).resolve().parents[1]/'asher/ui/home_companion'
        for p in root.rglob('*.js'):
            for rel in re.findall(r'''from\s+['"](\.[^'"]+)['"]''',p.read_text()):
                self.assertTrue((p.parent/rel).is_file(),f'{p.name}: {rel}')

    def test_runtime_preserves_legacy_invalid_binding_with_streaming_config(self):
        from asher.voice.runtime import VoiceRuntime,WakeWordModelBinding
        runtime=object.__new__(VoiceRuntime)
        runtime._wake_word_binding_override=WakeWordModelBinding(True,None)
        runtime._streaming_wake=None
        runtime._emit=lambda *args:None
        with patch.dict('os.environ',{'ASHER_PRELOAD_VOICE':'0','ASHER_WAKENET_MANIFEST':'missing.json'}):
            runtime._prepare_voice()
        self.assertIsNone(runtime._streaming_wake)

class DialogueRegressionTests(unittest.TestCase):
    def test_emotional_keyword_does_not_discard_actual_answer(self):
        from asher.agent.controller import CompanionController
        from asher.config import AsherConfig
        from asher.brain.plans import ProposedPlan
        from asher.types import AuthMethod
        with tempfile.TemporaryDirectory() as directory:
            controller=CompanionController(AsherConfig.load(directory))
            session=controller.create_owner_session(AuthMethod.LOCAL_UI)
            response='Check the input device in Settings, then record a short sample.'
            seen=[]
            def plan(text,context):
                seen.append(context)
                return ProposedPlan(text,response=response,provider='local-test',offline=True)
            with patch.object(controller.planner,'plan',side_effect=plan):
                reply=controller.handle_text('I am frustrated. How do I fix my microphone?',session)
                self.assertEqual(reply.text,response)
                controller.handle_text('What should I check next?',session)
                self.assertEqual(seen[-1]['local_conversation'][-1]['text'],response)
                guest=controller.create_guest_session()
                controller.handle_text('What were we talking about?',guest)
                self.assertEqual(seen[-1]['local_conversation'],[])
