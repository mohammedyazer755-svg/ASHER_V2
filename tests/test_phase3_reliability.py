from __future__ import annotations
import array
import json
import tempfile
import threading
import time
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from uuid import UUID, uuid4

from asher.agent.controller import CompanionController
from asher.brain.plans import ProposedPlan
from asher.brain.providers import OpenAIResponsesProvider, OllamaProvider
from asher.config import AsherConfig
from asher.core.cancellation import CancellationToken, CancelledError
from asher.core.requests import RequestManager, RequestContext, RequestBusyError, request_scope, current_request_id, run_request_process
from asher.core.state import AssistantState, StateStore
from asher.security.audit import AuditLog
from asher.security.confirmations import ConfirmationStore
from asher.security.policy import PolicyEngine, ToolPolicy
from asher.security.sessions import SessionManager
from asher.tools.registry import ToolRegistry, ToolDefinition, ToolContext, successful_result
from asher.types import Actor, AuthMethod, Role, RiskLevel, ToolCall, Evidence
from asher.ui.companion_adapter import CompanionDesktopController
from asher.ui.controller import ConversationTurn, DesktopController
from asher.voice.capture import AudioFrame, CapturedTurn
from asher.voice.runtime import VoiceRuntime
from asher.voice.pipeline import VoicePipelineResult, PipelineStatus
from asher.voice.types import TranscriptResult
from asher.voice.tts import TTSManager, VoiceProfile, VoiceProfileRegistry


def context():
    return RequestContext(str(uuid4()), CancellationToken())


class QuietTTS:
    selected_profile_name = 'offline_male'
    selected_profile = SimpleNamespace(name='offline_male', speed=1., style='')
    is_speaking = False
    def stop(self):
        return 0
    def speak_async(self, text, **kwargs):
        self.request_id = current_request_id()
        return SimpleNamespace()
    def close(self, **kwargs):
        pass


class Phase3ReliabilityTests(unittest.TestCase):
    def test_request_reservation_rejects_duplicates_and_old_finish(self):
        manager = RequestManager()
        first = manager.begin()
        self.assertEqual(UUID(first.request_id).version, 4)
        with self.assertRaises(RequestBusyError):
            manager.begin()
        manager.cancel()
        second = manager.begin()
        manager.finish(first)
        self.assertTrue(manager.busy)
        self.assertNotEqual(first.request_id, second.request_id)
        manager.finish(second)
        self.assertFalse(manager.busy)

    def test_cancelled_state_cannot_replace_new_state(self):
        states, events, old = StateStore(), [], context()
        states.subscribe(events.append)
        with request_scope(old):
            states.transition(AssistantState.THINKING)
        self.assertEqual(events[0].request_id, old.request_id)
        old.cancellation.cancel()
        states.transition(AssistantState.STANDBY)
        with request_scope(old):
            states.transition(AssistantState.SUCCESS)
        self.assertEqual(states.current, AssistantState.STANDBY)
        self.assertEqual(len(events), 2)

    def test_text_request_id_reaches_tools_audit_state_and_tts(self):
        with tempfile.TemporaryDirectory() as directory:
            companion = CompanionController(AsherConfig.load(directory))
            tts = QuietTTS()
            adapter = CompanionDesktopController(companion, tts=tts)
            events = []
            adapter.subscribe_state(events.append)
            try:
                reply = adapter.submit_text('open chrome')
                identity = reply.request_id
                self.assertEqual(UUID(identity).version, 4)
                self.assertEqual(tts.request_id, identity)
                self.assertTrue(all(turn.request_id == identity for turn in adapter.conversation()))
                self.assertTrue(any(turn.kind == 'tool' for turn in adapter.conversation()))
                self.assertTrue(any(item.event == 'tool_completed' and item.request_id == identity for item in adapter.audit_records()))
                self.assertTrue(any(event.request_id == identity for event in events))
                adapter.stop_current_task()
                self.assertTrue(any(item.event == 'request_cancelled' and item.request_id == identity for item in adapter.audit_records()))
                self.assertFalse(companion.emergency_stopped)
            finally:
                adapter.close()

    def test_cancel_before_planner_finishes_discards_late_reply(self):
        with tempfile.TemporaryDirectory() as directory:
            companion = CompanionController(AsherConfig.load(directory))
            adapter = CompanionDesktopController(companion, tts=QuietTTS())
            entered, release, finished = threading.Event(), threading.Event(), threading.Event()
            errors = []
            def slow(*args, **kwargs):
                entered.set()
                release.wait(2)
                finished.set()
                return ProposedPlan(goal='old', response='STALE RESPONSE', steps=())
            def run():
                try:
                    adapter.submit_text('old request')
                except CancelledError as error:
                    errors.append(error)
            try:
                with patch.object(companion.planner, 'plan', side_effect=slow):
                    worker = threading.Thread(target=run)
                    worker.start()
                    self.assertTrue(entered.wait(1))
                    start = time.monotonic()
                    adapter.stop_current_task()
                    worker.join(.5)
                    self.assertFalse(worker.is_alive())
                    self.assertLess(time.monotonic()-start, .5)
                adapter.submit_text('open chrome')
                release.set()
                self.assertTrue(finished.wait(1))
                self.assertTrue(errors)
                self.assertFalse(any('STALE RESPONSE' in turn.message for turn in adapter.conversation()))
            finally:
                release.set()
                adapter.close()

    def test_fallback_handler_cancellation_is_responsive(self):
        entered, release = threading.Event(), threading.Event()
        def slow(text):
            entered.set()
            release.wait(2)
            return 'stale'
        controller = DesktopController(command_handler=slow, tts=QuietTTS())
        errors = []
        def work():
            try:
                controller.submit_text('first')
            except CancelledError:
                errors.append(True)
        worker = threading.Thread(target=work)
        worker.start()
        try:
            self.assertTrue(entered.wait(1))
            controller.stop_current_task()
            worker.join(.5)
            self.assertFalse(worker.is_alive())
            self.assertTrue(errors)
            self.assertFalse(any(t.message == 'stale' for t in controller.conversation()))
        finally:
            release.set()
            worker.join(1)

    def test_tool_cancellation_does_not_wait_for_uncooperative_handler(self):
        with tempfile.TemporaryDirectory() as directory:
            registry = ToolRegistry(policy=PolicyEngine(), confirmations=ConfirmationStore(), audit=AuditLog(Path(directory)/'audit.jsonl'))
            entered, release = threading.Event(), threading.Event()
            token = CancellationToken()
            def slow(args, ctx):
                entered.set()
                release.wait(2)
                return successful_result(ctx.metadata['call_id'], 'slow', 'late', (Evidence('verified', 'late'),))
            registry.register(ToolDefinition('slow', 'slow', {'type':'object', 'properties':{}, 'required':[], 'additionalProperties':False}, ToolPolicy('conversation', RiskLevel.CONVERSATION), 5, slow, lambda args: ('local','slow',{})))
            session = SessionManager().create(Actor('guest','Guest',Role.GUEST), AuthMethod.NONE)
            errors = []
            def work():
                try:
                    registry.execute(ToolCall('slow'), ToolContext(session, token, True))
                except CancelledError:
                    errors.append(True)
            worker = threading.Thread(target=work)
            worker.start()
            try:
                self.assertTrue(entered.wait(1))
                token.cancel()
                worker.join(.5)
                self.assertFalse(worker.is_alive())
                self.assertTrue(errors)
            finally:
                release.set()
                worker.join(1)

    def test_openai_stream_closes_on_cancellation(self):
        entered, closed = threading.Event(), threading.Event()
        class Stream:
            def __iter__(self):
                entered.set()
                closed.wait(2)
                yield SimpleNamespace(type='response.output_text.delta', delta='{}')
            def close(self):
                closed.set()
        provider = OpenAIResponsesProvider(client=SimpleNamespace(responses=SimpleNamespace(create=lambda **kwargs: Stream())))
        root = context()
        errors = []
        def work():
            with request_scope(root):
                try:
                    provider.plan('hello', context={}, tool_schemas=[], registry=SimpleNamespace())
                except CancelledError:
                    errors.append(True)
        worker = threading.Thread(target=work)
        worker.start()
        self.assertTrue(entered.wait(1))
        root.cancellation.cancel()
        worker.join(.5)
        self.assertTrue(closed.is_set())
        self.assertFalse(worker.is_alive())
        self.assertTrue(errors)

    def runtime(self, directory, **kwargs):
        return VoiceRuntime(SimpleNamespace(config=AsherConfig.load(directory)), transcriber=object(), tts=QuietTTS(), **kwargs)

    def test_stt_request_identity_survives_pipeline(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = self.runtime(directory)
            transcript = TranscriptResult(raw_text='hello', normalized_text='hello', acoustic_confidence=.95, no_speech_probability=0.)
            observed = []
            def process(*args, **kwargs):
                observed.append(current_request_id())
                return VoicePipelineResult(PipelineStatus.ACCEPTED, transcript, 'hello')
            with patch.object(runtime.pipeline, 'process', side_effect=process):
                result = runtime._transcribe_turn(CapturedTurn(b'\0'*640,16000,1,True,False))
            self.assertEqual(result.transcript.request_id, observed[0])
            self.assertEqual(UUID(observed[0]).version, 4)

    def test_streaming_wake_discards_tts_audio_and_zeroes_meter(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = self.runtime(directory)
            runtime.tts.is_speaking = True
            fed = []
            runtime._streaming_wake = SimpleNamespace(reset=lambda: None, feed=lambda *args: fed.append(args))
            runtime._observe_microphone_frame(array.array('h',[16000]*320).tobytes(), speech_detected=True)
            runtime._capture_streaming_wake(iter([AudioFrame(array.array('h',[16000]*320).tobytes())]))
            self.assertEqual(fed, [])
            self.assertEqual(runtime.microphone_level, 0.)

    def test_ptt_authenticates_before_dispatch(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = self.runtime(directory)
            turn = CapturedTurn(b'\0'*640,16000,1,True,False)
            transcript = TranscriptResult(raw_text='open chrome', normalized_text='open chrome', acoustic_confidence=.95, no_speech_probability=0.)
            result = VoicePipelineResult(PipelineStatus.ACCEPTED, transcript, 'open chrome')
            session = object()
            with patch.object(runtime, '_capture_push_to_talk', return_value=turn), patch.object(runtime, '_authenticate_speaker', return_value=session) as auth, patch.object(runtime, '_transcribe_turn', return_value=result), patch.object(runtime, '_dispatch_command') as dispatch:
                runtime._run_push_to_talk(iter(()))
                auth.assert_called_once_with(turn)
                dispatch.assert_called_once_with('open chrome', session, transcript)

    def test_ptt_uses_real_frames_and_stops_on_release(self):
        with tempfile.TemporaryDirectory() as directory:
            runtime = self.runtime(directory)
            frame = AudioFrame(array.array('h',[16000]*320).tobytes())
            levels = []
            def frames():
                yield frame
                levels.append(runtime.microphone_level)
                runtime.end_push_to_talk()
                yield frame
            runtime.start_push_to_talk()
            turn = runtime._capture_push_to_talk(frames())
            self.assertEqual(turn.pcm16, frame.pcm16)
            self.assertGreater(levels[0], .45)
            self.assertEqual(runtime.microphone_level, 0.)

    def test_tts_keeps_request_identity_and_cancels_active_audio(self):
        entered = threading.Event()
        class Provider:
            def speak(self, text, profile, stop_event):
                entered.set()
                stop_event.wait(2)
            def stop(self):
                pass
        manager = TTSManager(VoiceProfileRegistry((VoiceProfile('test','Test','fake'),)), selected_profile='test')
        manager.register_provider('fake', Provider())
        root = context()
        try:
            with request_scope(root):
                handle = manager.speak_async('hello')
            self.assertTrue(entered.wait(1))
            root.cancellation.cancel()
            result = handle.result(.5)
            self.assertEqual(result.request_id, root.request_id)
            self.assertTrue(result.cancelled)
        finally:
            manager.close(wait=True)

    def test_tool_cards_escape_text_and_show_only_verified_pid(self):
        from asher.ui.conversation_home import format_tool_outcome_html, tool_outcome_label
        turn = ConversationTurn('Tool','Opened Spotify <script>',kind='tool',tool_name='app.open',status='verified',evidence=({'kind':'window_observed','process_id':14208},),outcome='verified')
        self.assertIn('[PID 14208]', tool_outcome_label(turn))
        self.assertNotIn('<script>', format_tool_outcome_html(turn))
        dry = ConversationTurn('Tool','Would open Spotify',kind='tool',status='verified',evidence=({'kind':'dry_run','process_id':14208},))
        self.assertTrue(tool_outcome_label(dry).startswith('Dry run'))
        self.assertNotIn('[PID', tool_outcome_label(dry))


    def test_approval_resume_preserves_original_request_id(self):
        from asher.brain.deterministic import ContactResolver
        with tempfile.TemporaryDirectory() as directory:
            companion = CompanionController(AsherConfig.load(directory), contact_resolver=ContactResolver(('Sam Lee',), {'sam':'Sam Lee'}))
            session = companion.create_owner_session(AuthMethod.LOCAL_UI)
            pending = companion.handle_text('ask Sam Lee whether he is ready to hang out', session)
            self.assertIsNotNone(pending.confirmation_id)
            reply = companion.approve(pending.confirmation_id, session)
            self.assertEqual(reply.request_id, pending.request_id)
            self.assertTrue(all(item.request_id == pending.request_id for item in reply.updates))
            self.assertTrue(all(item.result.request_id == pending.request_id for item in reply.updates if item.result))

    def test_owned_subprocess_is_terminated_on_stop(self):
        from asher.core.requests import cancel_owned_process
        import subprocess
        process = subprocess.Popen([sys.executable, '-B', '-c', 'import time; time.sleep(10)'])
        root = context()
        unlink = cancel_owned_process(process, root.cancellation)
        try:
            root.cancellation.cancel()
            process.wait(timeout=1)
            self.assertIsNotNone(process.returncode)
        finally:
            unlink()
            if process.poll() is None:
                process.kill()
                process.wait(timeout=1)

    def test_inventory_subprocess_obeys_request_cancellation(self):
        entered = threading.Event()
        root = context()
        errors = []
        def work():
            with request_scope(root):
                entered.set()
                try:
                    run_request_process([sys.executable, '-B', '-c', 'import time; time.sleep(10)'], timeout=15, capture_output=True, text=True, check=False)
                except CancelledError:
                    errors.append(True)
        worker = threading.Thread(target=work)
        worker.start()
        self.assertTrue(entered.wait(1))
        root.cancellation.cancel()
        worker.join(.5)
        self.assertFalse(worker.is_alive())
        self.assertTrue(errors)


    def test_ollama_stream_is_assembled_only_after_completion(self):
        content = json.dumps({'goal':'hello', 'response':'Ready', 'steps':[]})
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
            def __iter__(self):
                yield json.dumps({'message':{'content':content[:20]},'done':False}).encode()
                yield json.dumps({'message':{'content':content[20:]},'done':True}).encode()
            def close(self):
                pass
        root = context()
        with request_scope(root), patch('asher.brain.providers._urlopen', return_value=Response()) as http, patch.object(OllamaProvider, '_verify_local_model'):
            reply = OllamaProvider().plan('hello', context={'request_id':root.request_id}, tool_schemas=[], registry=SimpleNamespace())
            self.assertEqual(reply.response, 'Ready')
            body = json.loads(http.call_args.args[0].data)
            self.assertTrue(body['stream'])
            # Trace identity remains local metadata, outside provider context.
            self.assertNotIn(root.request_id, body['messages'][1]['content'])

    def test_ollama_stream_closes_on_cancellation(self):
        entered, closed = threading.Event(), threading.Event()
        class Response:
            def __enter__(self):
                return self
            def __exit__(self, *args):
                self.close()
            def __iter__(self):
                entered.set()
                closed.wait(2)
                yield b'{}'
            def close(self):
                closed.set()
        root = context()
        errors = []
        def work():
            with request_scope(root):
                try:
                    OllamaProvider().plan('hello', context={}, tool_schemas=[], registry=SimpleNamespace())
                except CancelledError:
                    errors.append(True)
        with patch('asher.brain.providers._urlopen', return_value=Response()), patch.object(OllamaProvider, '_verify_local_model'):
            worker = threading.Thread(target=work)
            worker.start()
            self.assertTrue(entered.wait(1))
            root.cancellation.cancel()
            worker.join(.5)
        self.assertTrue(closed.is_set())
        self.assertFalse(worker.is_alive())
        self.assertTrue(errors)


    def test_old_execution_worker_cannot_pick_up_a_replacement_plan(self):
        from asher.agent.loop import ActiveExecution
        from asher.types import ExecutionPlan
        with tempfile.TemporaryDirectory() as directory:
            companion = CompanionController(AsherConfig.load(directory))
            session = companion.create_owner_session(AuthMethod.LOCAL_UI)
            old = ActiveExecution(ExecutionPlan('old', ()), session, CancellationToken(), True)
            new = ActiveExecution(ExecutionPlan('new', ()), session, CancellationToken(), True)
            companion.loop._active = new
            with patch.object(companion.loop, '_run_active') as run:
                self.assertEqual(companion.loop._run_until_pause(old), [])
                run.assert_not_called()
            self.assertIs(companion.loop.active, new)

    def test_failed_tool_cannot_show_verified_success(self):
        from asher.ui.conversation_home import tool_outcome_label
        turn = ConversationTurn('Tool','Failed',kind='tool',status='verified',
                                evidence=({'kind':'window_observed','process_id':42},), tool_success=False)
        self.assertNotIn('\u2714', tool_outcome_label(turn))
        self.assertNotIn('[PID', tool_outcome_label(turn))


    def test_cancel_during_stt_audits_the_speech_request_identity(self):
        with tempfile.TemporaryDirectory() as directory:
            companion = CompanionController(AsherConfig.load(directory))
            adapter = CompanionDesktopController(companion, tts=QuietTTS())
            runtime = VoiceRuntime(companion, transcriber=object(), tts=QuietTTS())
            runtime._turn_request = context()
            adapter._voice_runtime = runtime
            identity = runtime._turn_request.request_id
            try:
                adapter.stop_current_task()
                self.assertTrue(runtime._turn_request.cancellation.cancelled)
                self.assertTrue(any(item.event == 'request_cancelled' and item.request_id == identity for item in adapter.audit_records()))
            finally:
                adapter.close()
