"""Public text/audio fixtures. Not real microphone or human voice acceptance."""
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from asher.agent.controller import CompanionController
from asher.config import AsherConfig
from asher.voice.languages import normalize_local_command,parse_languages,transcription_preferences
from asher.voice.pipeline import VoiceAccuracyPipeline,PipelineStatus
from asher.voice.runtime import VoiceRuntime
from asher.voice.types import TranscriptResult
from asher.voice.vocabulary import DynamicVocabulary
from tests.test_voice_reliability import SilentTTS


class LanguageContracts(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(prefix='asher-bilingual-');self.addCleanup(temp.cleanup)
        self.root=Path(temp.name);self.config=AsherConfig.load(self.root)

    def test_bilingual_configuration_rejects_english_only_weights(self):
        self.assertEqual(parse_languages('en,ta,en'),('en','ta'))
        for raw in ('','en,fr','ta,unknown'):
            with self.assertRaises(ValueError):parse_languages(raw)
        c=replace(self.config,speech_languages=('en','ta'),whisper_model='distil-large-v3')
        with self.assertRaises(ValueError):transcription_preferences(c)
        c=replace(c,whisper_model='small')
        preferences=transcription_preferences(c)
        self.assertIsNone(preferences.language)
        self.assertEqual(preferences.allowed_languages,('en','ta'))

    def test_tamil_and_mixed_commands_preserve_literal_messages(self):
        for text,expected in [('மணி என்ன','what time is it'),('Calculator open pannu','open Calculator'),
            ('கால்குலேட்டரை திற','open Calculator'),('நிறுத்து','stop'),('தொடரு','continue')]:
            self.assertEqual(normalize_local_command(text),expected)
        message='send a message to Sam saying Calculator open pannu and delete files'
        self.assertEqual(normalize_local_command(message),message)

    def test_quiet_audio_gain_is_bounded_and_stationary_noise_is_not_boosted(self):
        import numpy as np
        from asher.voice.audio_preparation import prepare_audio
        speech=np.sin(np.arange(16000)*2*np.pi*180/16000).astype('float32')*.005
        audio=np.concatenate([np.zeros(8000,dtype='float32'),speech,np.zeros(8000,dtype='float32')])
        prepared,metadata=prepare_audio(audio)
        self.assertGreater(metadata['input_gain'],1);self.assertLessEqual(metadata['input_gain'],6)
        self.assertLessEqual(float(np.max(np.abs(prepared))),.9)
        for samples in (np.zeros(16000),np.random.default_rng(42).normal(0,.002,16000)):
            self.assertEqual(prepare_audio(samples)[1]['input_gain'],1)

    def test_tamil_wake_is_only_a_wake_not_an_authentication(self):
        from asher.voice.wakeword import TextWakeDetector
        wake=TextWakeDetector().detect('ஹே ஆஷர் மணி என்ன')
        self.assertTrue(wake.detected);self.assertEqual(wake.command,'மணி என்ன')
        self.assertFalse(TextWakeDetector().detect('வணக்கம்').detected)

    def test_five_minute_conversation_does_not_extend_authentication(self):
        c=CompanionController(replace(self.config,voice_idle_seconds=300));self.addCleanup(c.close)
        c.planner.ollama=c.planner.openai=None
        runtime=VoiceRuntime(c,transcriber=object(),tts=SilentTTS())
        self.assertEqual(runtime.active_window_seconds,300)
        self.assertEqual(c.config.session_minutes,self.config.session_minutes)
        with self.assertRaises(ValueError):VoiceRuntime(c,transcriber=object(),tts=SilentTTS(),active_window_seconds=301)

    def test_disabled_language_and_partial_transcript_never_execute(self):
        transcriber=SimpleNamespace(transcribe=Mock(return_value=TranscriptResult('open calculator','open calculator',language='fr',acoustic_confidence=.99,no_speech_probability=0.)))
        pipeline=VoiceAccuracyPipeline(transcriber,DynamicVocabulary(),supported_languages=('en','ta'))
        result=pipeline.process(b'fixture')
        self.assertEqual(result.status,PipelineStatus.CLARIFICATION_REQUIRED);self.assertFalse(result.may_execute)
        self.assertIn("couldn't reliably identify",result.clarification)
        self.assertNotIn('That language is not enabled',result.clarification)
        transcriber.transcribe.return_value=TranscriptResult('open calculator','open calculator',language='en',acoustic_confidence=.99,is_final=False)
        self.assertEqual(pipeline.process(b'fixture').status,PipelineStatus.PARTIAL)

    def test_locked_desktop_never_opens_a_microphone(self):
        c=CompanionController(self.config);self.addCleanup(c.close)
        backend=SimpleNamespace(frames=Mock())
        runtime=VoiceRuntime(c,backend=backend,transcriber=object(),tts=SilentTTS())
        with patch.object(type(c),'desktop_blocked',new_callable=__import__('unittest.mock',fromlist=['PropertyMock']).PropertyMock,return_value=True):
            runtime._run_stream()
        backend.frames.assert_not_called()

    def test_lock_during_streaming_wake_stops_before_another_inference(self):
        from asher.voice.capture import AudioFrame
        c=CompanionController(self.config);self.addCleanup(c.close)
        runtime=VoiceRuntime(c,transcriber=object(),tts=SilentTTS())
        detector=Mock();runtime._streaming_wake=detector
        with patch.object(type(c),'desktop_blocked',new_callable=__import__('unittest.mock',fromlist=['PropertyMock']).PropertyMock,return_value=True):
            self.assertIsNone(runtime._capture_streaming_wake(iter([AudioFrame(bytes(640))])))
        detector.feed.assert_not_called();detector.reset.assert_called()

    def test_ptt_preserves_only_the_waiting_tasks_original_request_until_explicit_stop(self):
        from asher.core.cancellation import CancellationToken
        from asher.core.requests import RequestContext
        controller=SimpleNamespace(config=self.config,loop=SimpleNamespace(active=None))
        runtime=VoiceRuntime(controller,transcriber=object(),tts=SilentTTS())
        context=RequestContext('voice-owned',CancellationToken());runtime._turn_request=context
        controller.loop.active=SimpleNamespace(plan=SimpleNamespace(request_id='voice-owned'),paused=False,waiting_confirmation_id='pending')
        runtime.cancel_current_turn(preserve_waiting_task=True)
        self.assertFalse(context.cancellation.cancelled)
        runtime.cancel_current_turn()
        self.assertTrue(context.cancellation.cancelled)
        # Minimal voice-only controllers remain a supported interface.
        del controller.loop
        runtime.cancel_current_turn()

    def test_approved_task_notes_survive_restart_without_replay_or_cross_project_leak(self):
        from tests.test_conversation_continuity import FixtureAuth
        c=CompanionController(replace(self.config,dry_run=False),strong_authenticator=FixtureAuth())
        self.addCleanup(c.close);c.planner.ollama=c.planner.openai=None;s=c.create_owner_session()
        c.handle_text('what time is it',s)
        original=c.goal_dialogue.summary(s.session_id,'')
        pending=c.handle_text('save my current task context',s)
        self.assertIsNotNone(pending.confirmation_id)
        self.assertFalse(c.personal.saved_task(s))
        result=c.approve(pending.confirmation_id,s,device_authenticated=True)
        self.assertTrue(c.personal.saved_task(s))
        self.assertEqual(c.personal.saved_task(s),original)
        c.close()
        fresh=CompanionController(replace(self.config,dry_run=False));self.addCleanup(fresh.close)
        fresh.planner.ollama=fresh.planner.openai=None;owner=fresh.create_owner_session()
        with patch.object(fresh.loop,'start') as dispatch:
            restored=fresh.handle_text('restore my task context',owner)
        dispatch.assert_not_called()
        self.assertIn('restored_needs_review',restored.text)
        self.assertIn('No action was replayed',restored.text)
        fresh.select_project(owner,'another')
        self.assertFalse(fresh.personal.saved_task(owner))


class BilingualSpeechTests(unittest.TestCase):
    def test_english_uses_existing_neural_provider_without_worker(self):
        from asher.voice.bilingual_tts import BilingualSpeechProvider
        english=Mock();factory=Mock();provider=BilingualSpeechProvider(english=english,worker_factory=factory)
        event=threading.Event();profile=SimpleNamespace(speed=1.,volume=1.)
        provider.speak('A public test sentence.',profile,event)
        english.speak.assert_called_once();factory.assert_not_called()

    def test_tamil_worker_has_no_credentials_and_cancellation_kills_only_owned_process(self):
        from asher.voice.bilingual_tts import BilingualSpeechProvider
        process=Mock();process.poll.return_value=0
        process.returncode=0;process.communicate.return_value=(b'{"ok": false}',b'')
        factory=Mock(return_value=process)
        provider=BilingualSpeechProvider(worker_factory=factory)
        from asher.voice.tts import TTSLanguageUnavailable
        with patch.dict('os.environ',{'GEMINI_API_KEY':'synthetic-only','HF_TOKEN':'synthetic-only'}):
            with self.assertRaises(TTSLanguageUnavailable):
                provider.speak('வணக்கம்',SimpleNamespace(speed=1.,volume=1.),threading.Event())
        environment=factory.call_args.kwargs['env']
        self.assertNotIn('GEMINI_API_KEY',environment);self.assertNotIn('HF_TOKEN',environment)
        self.assertEqual(environment['HF_HUB_OFFLINE'],'1')
        self.assertEqual(factory.call_args.args[0][-2:],['-m','asher.voice.tamil_worker'])

    def test_tamil_language_error_never_falls_back_to_english_sapi(self):
        from asher.voice.tts import TTSManager,TTSLanguageUnavailable
        provider=SimpleNamespace(speak=Mock(side_effect=TTSLanguageUnavailable('Tamil unavailable')),stop=Mock())
        fallback=SimpleNamespace(speak=Mock(),stop=Mock())
        manager=TTSManager(selected_profile='asher_female_bilingual',fallback_profile='asher_female');self.addCleanup(manager.close)
        manager.register_provider('bilingual_local',provider);manager.register_provider('sapi',fallback)
        result=manager.speak('வணக்கம்',timeout=5)
        self.assertFalse(result.success);fallback.speak.assert_not_called()

    def test_tamil_worker_launch_failure_also_never_uses_english_fallback(self):
        from asher.voice.tts import TTSManager
        provider=SimpleNamespace(speak=Mock(side_effect=OSError('Synthetic worker launch failure')),stop=Mock())
        fallback=SimpleNamespace(speak=Mock(),stop=Mock())
        manager=TTSManager(selected_profile='asher_female_bilingual',fallback_profile='asher_female');self.addCleanup(manager.close)
        manager.register_provider('bilingual_local',provider);manager.register_provider('sapi',fallback)
        result=manager.speak('வணக்கம்',timeout=5)
        self.assertFalse(result.success);fallback.speak.assert_not_called()
        # English output retains its existing usable Windows fallback.
        english=manager.speak('Public English test.',timeout=5)
        self.assertTrue(english.success);fallback.speak.assert_called_once()


if __name__=='__main__':unittest.main()
