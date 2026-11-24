"""Actual app/voice contracts with fake OS boundaries; no real mic or messages."""
from dataclasses import replace
from itertools import count
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from asher.agent.controller import CompanionController
from asher.config import AsherConfig
from asher.tools.windows import AppEntry,AppResolution,AppCatalog,WindowsAppTools
from asher.types import ActionOutcome,utc_now
from asher.ui.companion_adapter import CompanionDesktopController
from asher.voice.pipeline import VoiceAccuracyPipeline
from asher.voice.runtime import VoiceRuntimeEvent
from asher.voice.types import TranscriptResult
from asher.voice.vocabulary import DynamicVocabulary
from tests.test_flagship_workflows import _SilentTTS


class AppCommandReliabilityTests(unittest.TestCase):
    def setUp(self):
        root=tempfile.TemporaryDirectory(prefix='asher-app-reliability-');self.addCleanup(root.cleanup)
        self.c=CompanionController(replace(AsherConfig.load(root.name),dry_run=False));self.addCleanup(self.c.close)
        self.c.planner.openai=self.c.planner.ollama=None
        self.adapter=CompanionDesktopController(self.c,tts=_SilentTTS());self.addCleanup(self.adapter.close)

    def transcript(self,text='open chrome',*,final=True,language='en'):
        return TranscriptResult(text,text,is_final=final,acoustic_confidence=.4,no_speech_probability=.01,language=language)

    def reject(self,text='open chrome',*,final=True):
        self.adapter._on_voice_event(VoiceRuntimeEvent('clarification','Not confident',
            self.transcript(text,final=final),request_id='public-voice-fixture'))

    def test_chrome_start_menu_id_requires_actual_chrome_process(self):
        entry=AppEntry('Google Chrome','start_app',('Chrome',))
        tools=WindowsAppTools(Mock())
        with patch('asher.tools.windows.window_process_id',return_value=42),patch('asher.tools.windows.process_image',return_value='C:/Public/chrome.exe'):
            self.assertEqual(tools._matching_process(entry,10),42)
        with patch('asher.tools.windows.window_process_id',return_value=42),patch('asher.tools.windows.process_image',return_value='C:/Public/other.exe'):
            self.assertEqual(tools._matching_process(entry,10),0)

    def test_shared_voice_simple_app_requests_reobserve_existing_windows(self):
        cases=[('chrome',AppEntry('Google Chrome','start_app',('Chrome',)),'New Tab - Google Chrome','chrome.exe',None),
               ('whatsapp',AppEntry('WhatsApp','start_app',('5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App',)),
                'WhatsApp','WhatsApp.Root.exe','5319275A.WhatsAppDesktop_cv1g1gvanyjgm')]
        for command,entry,title,image,family in cases:
            with self.subTest(command=command),patch.dict('os.environ',{'ASHER_SHARED_VOICE':'1'}):
                session=self.c.create_shared_voice_session()
                with patch.object(AppCatalog,'resolve',return_value=AppResolution(entry)), \
                    patch('asher.tools.windows.subprocess.Popen',return_value=Mock(pid=41)), \
                    patch('asher.tools.windows.visible_windows',return_value=[(10,title)]), \
                    patch('asher.tools.windows.window_process_id',return_value=42), \
                    patch('asher.tools.windows.process_image',return_value=image), \
                    patch('asher.tools.windows.process_package_family',return_value=family), \
                    patch('asher.tools.windows.time',SimpleNamespace(monotonic=Mock(side_effect=count(0.,1.)),sleep=Mock(),time=lambda:0)):
                    reply=self.c.handle_text('open '+command,session,source='speech')
                self.assertEqual(reply.outcome,ActionOutcome.VERIFIED)

    def test_rejected_final_app_open_waits_for_owner_review_and_never_autoexecutes(self):
        with patch.object(self.adapter,'submit_text') as submit:
            self.reject()
            submit.assert_not_called()
            pending=self.adapter.pending_action()
            self.assertIsNotNone(pending)
            self.assertEqual(pending.action,'voice.review')
            self.adapter.approve_pending()
            submit.assert_called_once_with('open Google Chrome')

    def test_confidence_gate_remains_closed_while_known_app_can_be_reviewed(self):
        transcriber=SimpleNamespace(transcribe=lambda *a,**k:self.transcript())
        pipeline=VoiceAccuracyPipeline(transcriber,DynamicVocabulary(),supported_languages=('en','ta'))
        result=pipeline.process(b'public fake audio')
        self.assertFalse(result.may_execute)
        self.assertEqual(result.status.value,'low_confidence')
        self.assertIn('Review',result.clarification)

    def test_partial_message_compound_and_unknown_app_never_offer_one_click_execution(self):
        for text,final in [('open chrome',False),('send hello to Sam',True),
            ('open chrome and send hello to Sam',True),('open unknown app',True)]:
            with self.subTest(text=text,final=final),patch.object(self.adapter,'submit_text') as submit:
                self.reject(text,final=final)
                self.assertIsNone(self.adapter.pending_action());submit.assert_not_called()

    def test_new_text_or_new_rejected_utterance_revokes_old_voice_review(self):
        self.reject();self.assertIsNotNone(self.adapter.pending_action())
        self.adapter.submit_text('how are you')
        self.assertIsNone(self.adapter.pending_action())
        self.reject();self.assertIsNotNone(self.adapter.pending_action())
        self.reject('unrelated public question')
        self.assertIsNone(self.adapter.pending_action())

    def test_expired_review_and_stop_cannot_dispatch(self):
        from datetime import timedelta
        self.reject()
        self.adapter._manual_pending=replace(self.adapter.pending_action(),expires_at=utc_now()-timedelta(seconds=1))
        with patch.object(self.adapter,'submit_text') as submit:
            self.assertFalse(self.adapter.approve_pending());submit.assert_not_called()
        self.reject();self.adapter.stop_current_task()
        self.assertIsNone(self.adapter.pending_action())

    def test_voice_review_never_shadows_a_real_sensitive_confirmation(self):
        session=self.adapter._owner_session
        pending=self.c.handle_text('remember that colour is blue',session)
        self.assertIsNotNone(pending.confirmation_id)
        self.reject('open whatsapp')
        self.assertIsNone(self.adapter._manual_pending)
        self.assertEqual(self.adapter.pending_action().confirmation_id,pending.confirmation_id)

    def test_package_family_and_process_checks_are_not_replaced_with_title_only(self):
        entry=AppEntry('WhatsApp','start_app',('5319275A.WhatsAppDesktop_cv1g1gvanyjgm!App',))
        tools=WindowsAppTools(Mock())
        with patch('asher.tools.windows.window_process_id',return_value=42), \
            patch('asher.tools.windows.process_image',return_value='chrome.exe'), \
            patch('asher.tools.windows.process_package_family',return_value=None):
            self.assertEqual(tools._matching_process(entry,10),0)


if __name__=='__main__':unittest.main()
