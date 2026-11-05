"""P02 control-flow and diagnostic fixtures, not real microphone accuracy trials."""
from __future__ import annotations

import array
from dataclasses import replace
import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch
from uuid import uuid4

from asher.agent.controller import CompanionController
from asher.config import AsherConfig
from asher.core.cancellation import CancellationToken, CancelledError
from asher.core.requests import RequestContext, request_scope
from asher.core.state import AssistantState
from asher.ui.companion_adapter import CompanionDesktopController
from asher.voice.capture import AudioFrame, CapturedTurn, TurnCapture, VadConfig, VoiceActivityDetector
from asher.voice.diagnostics import voice_readiness
from asher.voice.pipeline import PipelineStatus, VoiceAccuracyPipeline
from asher.voice.runtime import AudioDeviceError, SoundDeviceBackend, VoiceRuntime, VoiceRuntimeEvent
from asher.voice.telemetry import LatencyTracker
from asher.voice.transcription import FasterWhisperTranscriber, TranscriptionConfig
from asher.voice.tts import TTSManager, VoiceProfile, VoiceProfileRegistry
from asher.voice.types import TranscriptResult
from asher.voice.vocabulary import DynamicVocabulary


def frame(rate=16000):
    return AudioFrame(array.array('h', [12000] * 320).tobytes(), rate)


def transcript(text='Hey Asher what time is it', **kwargs):
    return TranscriptResult(text, text, acoustic_confidence=.99, no_speech_probability=0., **kwargs)


class SilentTTS:
    is_speaking = False
    selected_profile_name = 'asher_male'
    selected_profile = SimpleNamespace(name='asher_male', speed=1., style='', provider='sapi')
    def stop(self):
        self.is_speaking = False
        return 0
    def speak_async(self, *args, **kwargs): return SimpleNamespace()
    def close(self, **kwargs): pass


class VoiceReliabilityTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory(prefix='asher-p02-')
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.controller = CompanionController(AsherConfig.load(self.root))
        self.controller.planner.ollama = self.controller.planner.openai = None

    def runtime(self, **kwargs):
        return VoiceRuntime(self.controller, transcriber=kwargs.pop('transcriber', object()),
                            tts=kwargs.pop('tts', SilentTTS()), **kwargs)

    def test_provisional_pipeline_result_cannot_execute_or_invoke_cloud_fallback(self):
        local = SimpleNamespace(transcribe=Mock(return_value=transcript('open calculator', is_final=False)))
        remote = SimpleNamespace(transcribe=Mock())
        pipeline = VoiceAccuracyPipeline(local, DynamicVocabulary(), fallback_transcriber=remote)
        result = pipeline.process(b'fixture', allow_remote_fallback=True)
        self.assertEqual(result.status, PipelineStatus.PARTIAL)
        self.assertFalse(result.may_execute)
        self.assertIsNone(result.executable_command)
        remote.transcribe.assert_not_called()

    def test_segment_previews_are_provisional_until_decode_finishes(self):
        class Model:
            def transcribe(self, *args, **kwargs):
                def segments():
                    yield SimpleNamespace(text='open', start=0., end=.2, avg_logprob=-.01, no_speech_prob=0.)
                    self.assert_preview()
                    yield SimpleNamespace(text=' calculator', start=.2, end=.4, avg_logprob=-.01, no_speech_prob=0.)
                return segments(), SimpleNamespace(language='en', duration=.4)
        previews = []
        model = Model()
        model.assert_preview = lambda: self.assertEqual([p.normalized_text for p in previews], ['open'])
        transcriber = FasterWhisperTranscriber(TranscriptionConfig(device='cpu'), model_factory=lambda *a, **kw: model)
        result = transcriber.transcribe(b'fixture', on_partial=previews.append)
        self.assertEqual(result.normalized_text, 'open calculator')
        self.assertTrue(result.is_final)
        self.assertEqual(len(previews), 2)
        self.assertTrue(all(not p.is_final for p in previews))

    def test_cancelled_segment_decode_does_not_retry_on_cpu(self):
        token = CancellationToken()
        class Model:
            def transcribe(self, *args, **kwargs):
                def segments():
                    yield SimpleNamespace(text='open', start=0., end=.2)
                    token.cancel()
                    yield SimpleNamespace(text=' calculator', start=.2, end=.4)
                return segments(), None
        factory = Mock(return_value=Model())
        transcriber = FasterWhisperTranscriber(TranscriptionConfig(device='cuda'), model_factory=factory)
        with self.assertRaises(CancelledError):
            transcriber.transcribe(b'fixture', cancellation=token)
        factory.assert_called_once()

    def test_runtime_preview_has_request_id_and_never_enters_history(self):
        events = []
        runtime = self.runtime(on_event=events.append)
        adapter = CompanionDesktopController(self.controller, tts=SilentTTS())
        self.addCleanup(adapter.close)
        context = RequestContext(str(uuid4()), CancellationToken())
        runtime._turn_request = context
        with request_scope(context):
            runtime._partial_transcript(transcript('provisional private fixture'))
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].request_id, context.request_id)
        self.assertFalse(events[0].transcript.is_final)
        adapter._on_voice_event(events[0])
        self.assertEqual(adapter.conversation(), ())
        self.assertIn('provisional', adapter.status().message)
        context.cancellation.cancel()
        with request_scope(context):
            runtime._partial_transcript(transcript('late fixture'))
        self.assertEqual(len(events), 1)

    def test_runtime_dispatch_rejects_partial_even_if_caller_bypasses_pipeline(self):
        runtime = self.runtime()
        runtime._turn_request = RequestContext(str(uuid4()), CancellationToken())
        with patch.object(self.controller, 'handle_text') as handler:
            runtime._dispatch_command('open calculator', self.controller.create_owner_session(), transcript(is_final=False))
        handler.assert_not_called()

    def test_cancel_mid_ptt_discards_audio_instead_of_finalizing(self):
        runtime = self.runtime()
        def frames():
            yield frame()
            runtime.cancel_current_turn()
            yield frame()
        runtime.start_push_to_talk()
        with patch.object(runtime, '_transcribe_turn') as decode:
            runtime._run_push_to_talk(frames())
        decode.assert_not_called()
        self.assertEqual(runtime.microphone_level, 0.)
        self.assertFalse(runtime._ptt_held.is_set())
        self.assertFalse(runtime._ptt_requested.is_set())

    def test_cancel_before_ptt_preparation_finishes_never_opens_microphone(self):
        backend = SimpleNamespace(frames=Mock())
        runtime = self.runtime(backend=backend)
        runtime._ptt_only = True
        runtime.start_push_to_talk()
        with patch.object(runtime, '_prepare_voice', side_effect=runtime.cancel_current_turn):
            runtime.run_forever()
        backend.frames.assert_not_called()

    def test_ptt_release_finalizes_but_truncated_maximum_never_dispatches(self):
        runtime = self.runtime()
        runtime.start_push_to_talk()
        def frames():
            yield frame()
            runtime.end_push_to_talk()
            yield frame()
        turn = runtime._capture_push_to_talk(frames())
        self.assertTrue(turn.finalized)
        self.assertEqual(turn.pcm16, frame().pcm16)
        runtime.start_push_to_talk()
        truncated = runtime._capture_push_to_talk(iter([frame()] * 800))
        self.assertFalse(truncated.finalized)
        with patch.object(runtime.pipeline, 'process') as process:
            result = runtime._transcribe_turn(truncated)
        self.assertFalse(result.may_execute)
        process.assert_not_called()

    def test_vad_cap_without_endpoint_is_not_finalized(self):
        capture = TurnCapture(VoiceActivityDetector(VadConfig(max_turn_ms=100, pre_roll_ms=20)))
        result = capture.capture([frame()] * 20)
        self.assertTrue(result.pcm16)
        self.assertFalse(result.finalized)
        self.assertFalse(result.ended_on_silence)

    def test_ptt_barge_in_discards_playback_and_echo_tail_then_accepts_fresh_audio(self):
        now = [0.]
        tts = SilentTTS()
        tts.is_speaking = True
        events = []
        backend = SimpleNamespace(flush=Mock())
        runtime = self.runtime(tts=tts, backend=backend, clock=lambda: now[0], on_event=events.append)
        old = RequestContext(str(uuid4()), CancellationToken())
        runtime._turn_request = old
        runtime.start_push_to_talk()
        self.assertTrue(old.cancellation.cancelled)
        self.assertFalse(tts.is_speaking)
        def frames():
            yield frame()  # Echo tail.
            now[0] = .5
            yield frame()  # Flush boundary; still not a command.
            yield frame()  # Fresh PTT speech.
            runtime.end_push_to_talk()
            yield frame()
        turn = runtime._capture_push_to_talk(frames())
        self.assertEqual(turn.pcm16, frame().pcm16)
        self.assertTrue(turn.finalized)
        self.assertEqual([e.kind for e in events], ['barge_in', 'ptt_ready'])
        self.assertGreaterEqual(backend.flush.call_count, 2)

    def test_invalid_rate_discards_capture_and_recovers_only_twice(self):
        class Backend:
            opens = 0
            def frames(self, cancellation):
                self.opens += 1
                yield frame(44100)
        backend = Backend()
        events = []
        runtime = self.runtime(backend=backend, on_event=events.append)
        runtime._recovery_stop.wait = Mock(return_value=False)
        with patch.object(runtime, '_prepare_voice'), patch.object(runtime, '_transcribe_turn') as decode:
            runtime.run_forever()
        self.assertEqual(backend.opens, 3)
        self.assertEqual(runtime.latency.counters()['device_reopens'], 2)
        self.assertEqual(events[-1].kind, 'voice_unavailable')
        self.assertEqual(runtime.microphone_level, 0.)
        decode.assert_not_called()

    def test_disconnect_discards_partial_turn_and_fresh_stream_can_finish_command(self):
        class Backend:
            opens = 0
            def frames(self, cancellation):
                self.opens += 1
                if self.opens == 1:
                    yield frame()
                    raise AudioDeviceError('fixture_disconnected')
                yield from [frame()] * 10
                yield from [AudioFrame(b'\0' * 640)] * 28
        backend = Backend()
        transcriber = SimpleNamespace(transcribe=Mock(return_value=transcript()))
        runtime = self.runtime(backend=backend, transcriber=transcriber)
        runtime._recovery_stop.wait = Mock(return_value=False)
        with patch.object(runtime, '_prepare_voice'):
            runtime.run_forever()
        self.assertEqual(backend.opens, 2)
        transcriber.transcribe.assert_called_once()
        self.assertEqual(runtime.latency.counters()['final_commands'], 1)
        timing = runtime.latency.events()
        self.assertTrue(any(e['stage'] == 'finalized_to_reply' and e['request_id'] for e in timing))

    def test_stop_interrupts_recovery_backoff(self):
        runtime = self.runtime()
        def failure():
            runtime._recovery_stop.set()
            raise AudioDeviceError('fixture')
        with patch.object(runtime, '_prepare_voice'), patch.object(runtime, '_run_stream', side_effect=failure) as stream:
            runtime.run_forever()
        stream.assert_called_once()

    def test_callback_backend_cancellation_does_not_wait_for_a_device_read(self):
        entered, closed = threading.Event(), threading.Event()
        class Stream:
            active = True
            def __init__(self, **kwargs): pass
            def __enter__(self):
                entered.set()
                return self
            def __exit__(self, *args): closed.set()
        backend = SoundDeviceBackend()
        token = CancellationToken()
        def run():
            for _ in backend.frames(token): pass
        with patch.dict(sys.modules, {'sounddevice': SimpleNamespace(RawInputStream=Stream)}):
            worker = threading.Thread(target=run)
            worker.start()
            try:
                self.assertTrue(entered.wait(1))
                token.cancel()
                worker.join(.3)
                self.assertFalse(worker.is_alive())
                self.assertTrue(closed.is_set())
            finally:
                token.cancel()
                worker.join(1)

    def test_callback_overflow_fails_closed_and_flush_clears_discarded_boundary(self):
        class Stream:
            def __init__(self, **kwargs): self.callback = kwargs['callback']
            def __enter__(self):
                for _ in range(33): self.callback(b'\0' * 640, 320, None, False)
                return self
            def __exit__(self, *args): pass
        backend = SoundDeviceBackend()
        with patch.dict(sys.modules, {'sounddevice': SimpleNamespace(RawInputStream=Stream)}):
            with self.assertRaises(AudioDeviceError): next(backend.frames())
        backend.flush()
        self.assertFalse(backend._fault.is_set())
        self.assertTrue(backend._queue.empty())

    def test_stale_speech_completion_cannot_replace_new_listening_state(self):
        runtime = self.runtime()
        runtime._speech_generation = 2
        runtime.states.transition(AssistantState.LISTENING)
        handle = SimpleNamespace(wait=lambda: SimpleNamespace(success=True, cancelled=False))
        runtime._watch_speech(handle, AssistantState.STANDBY, 1, runtime.latency.now())
        self.assertEqual(runtime.states.current, AssistantState.LISTENING)

    def test_provider_that_ignores_stop_stays_echo_suppressed_and_stop_is_bounded(self):
        entered, release_speech, entered_stop, release_stop = (threading.Event() for _ in range(4))
        class Provider:
            def speak(self, *args):
                entered.set()
                release_speech.wait(2)
            def stop(self):
                entered_stop.set()
                release_stop.wait(2)
        manager = TTSManager(VoiceProfileRegistry((VoiceProfile('fixture', 'Fixture', 'fixture'),)), selected_profile='fixture')
        manager.register_provider('fixture', Provider())
        try:
            handle = manager.speak_async('Private fixture speech')
            self.assertTrue(entered.wait(1))
            started = time.monotonic()
            manager.stop()
            self.assertLess(time.monotonic() - started, .2)
            self.assertTrue(entered_stop.wait(1))
            self.assertTrue(manager.is_speaking)
            runtime = self.runtime(tts=manager)
            self.assertTrue(runtime._ingestion_suspended())
            queued = manager.speak_async('Must not overlap a pending provider stop')
            release_speech.set()
            self.assertTrue(handle.result(1).cancelled)
            self.assertFalse(queued.result(1).success)
        finally:
            release_speech.set()
            release_stop.set()
            manager.close(wait=True)

    def test_timing_percentiles_are_bounded_correlated_and_privacy_safe(self):
        tracker = LatencyTracker()
        identity = str(uuid4())
        for value in range(1, 21):
            tracker.record('controller', 0., value / 1000, request_id=identity)
        self.assertEqual(tracker.snapshot()['controller']['p50_ms'], 10.)
        self.assertEqual(tracker.snapshot()['controller']['p95_ms'], 19.)
        tracker.record('controller', 0., 9., request_id=identity, outcome='cancelled')
        self.assertEqual(tracker.snapshot()['controller']['count'], 20)
        for _ in range(600): tracker.record('capture', 1., 2.)
        self.assertEqual(len(tracker.events()), 500)
        self.assertEqual(tracker.snapshot()['capture']['count'], 100)
        with self.assertRaises(ValueError): tracker.count('PRIVATE TRANSCRIPT')
        with self.assertRaises(ValueError): tracker.record('PRIVATE TRANSCRIPT', 0., 1.)
        self.assertNotIn('PRIVATE TRANSCRIPT', json.dumps(tracker.events()))

    def test_inventory_lists_devices_without_opening_stream_or_claiming_accuracy(self):
        audio = SimpleNamespace(query_devices=Mock(return_value={'name': 'Fixture audio', 'default_samplerate': 48000}),
                                check_input_settings=Mock(), RawInputStream=Mock(side_effect=AssertionError('No capture')))
        report = voice_readiness(self.controller.config, audio=audio)
        audio.RawInputStream.assert_not_called()
        self.assertTrue(report['microphone']['pcm16_mono_16khz_supported'])
        self.assertEqual(report['voice_quality'], 'OWNER_TRIALS_REQUIRED')
        self.assertEqual(report['voiceguard']['status'], 'not_enrolled_guest_policy_applies')
        self.assertEqual(report['whisper']['weights'], 'NOT_CHECKED')

    def test_diagnostics_cli_inventory_does_not_start_runtime(self):
        import voice_diagnostics
        with patch('asher.voice.diagnostics.voice_readiness', return_value={'voice_quality': 'OWNER_TRIALS_REQUIRED'}), \
             patch('asher.voice.runtime.VoiceRuntime') as runtime, patch('sys.stdout', new_callable=io.StringIO) as out:
            self.assertEqual(voice_diagnostics.main(['--json', '--runtime-dir', str(self.root)]), 0)
        runtime.assert_not_called()
        self.assertIn('OWNER_TRIALS_REQUIRED', out.getvalue())

    def test_emergency_stop_and_text_fallback_work_after_device_failure(self):
        runtime = self.runtime()
        with patch.object(runtime, '_prepare_voice'), patch.object(runtime, '_run_stream', side_effect=AudioDeviceError('fixture')):
            runtime._recovery_stop.wait = Mock(return_value=False)
            runtime.run_forever()
        session = self.controller.create_owner_session()
        reply = self.controller.handle_text('what time is it', session)
        self.assertEqual(reply.updates[-1].outcome.value, 'dry_run')
        self.controller.emergency_stop()
        self.assertTrue(self.controller.emergency_stopped)
        runtime.stop()
        self.assertTrue(runtime._stop.cancelled)
