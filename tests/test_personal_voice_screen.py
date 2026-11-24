"""Public synthetic voice/screen fixtures, not real microphone or owner approval."""
from dataclasses import replace
import io
import json
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from asher.agent.controller import CompanionController
from asher.config import AsherConfig
from asher.personal.screen import analyze_image,identity
from asher.types import ActionOutcome
from asher.voice.neural_tts import KokoroSpeechProvider
from asher.voice.tts import DEFAULT_VOICE_PROFILES,build_default_tts
from tests.test_conversation_continuity import FixtureAuth
from tests.test_tts import RecordingProvider


class PersonalVoiceScreenTests(unittest.TestCase):
    def test_missing_neural_assets_fall_back_to_local_female(self):
        with tempfile.TemporaryDirectory() as temp:
            tts=build_default_tts(selected_profile='asher_female_neural',neural_model_root=temp)
            tts.register_provider('sapi',RecordingProvider())
            try:
                result=tts.speak('Public test',timeout=3)
                self.assertTrue(result.success)
                self.assertEqual(result.profile_name,'asher_female')
                self.assertNotEqual(result.provider,'openai')
            finally:tts.close()

    def test_neural_stream_closes_and_cancellation_prevents_synthesis(self):
        import numpy as np
        import sounddevice as sd
        engine=SimpleNamespace(create=Mock(return_value=(np.ones(240,dtype='float32')*.1,24000)))
        streams=[]
        class Stream:
            def __init__(self,**kwargs):self.kwargs=kwargs;self.closed=False;streams.append(self)
            def __enter__(self):
                output=np.zeros((480,1),dtype='float32')
                try:self.kwargs['callback'](output,480,None,None)
                except sd.CallbackStop:pass
                self.kwargs['finished_callback']()
                return self
            def __exit__(self,*_):self.closed=True
            def abort(self):self.kwargs['finished_callback']()
        provider=KokoroSpeechProvider(engine_factory=lambda:engine,stream_factory=Stream)
        profile=next(p for p in DEFAULT_VOICE_PROFILES if p.name=='asher_female_neural')
        stop=threading.Event();provider.speak('Public sample.',profile,stop)
        self.assertTrue(streams[0].closed)
        engine.create.assert_called_once()
        stop.set();provider.speak('Must not synthesize.',profile,stop)
        engine.create.assert_called_once()

    def test_screen_transport_is_local_bounded_and_never_exposes_tools(self):
        from PIL import Image
        image=Image.new('RGB',(120,80),'navy');image.putpixel((20,20),(255,200,0))
        calls=[]
        def transport(request,**kwargs):
            calls.append(request)
            return io.BytesIO(json.dumps({'done':True,'message':{'content':'A synthetic coloured square.'}}).encode())
        with patch('asher.brain.providers.OllamaProvider.discover',return_value={'local_weights':True}):
            answer=analyze_image(image,'Describe the public square.',transport=transport)
        self.assertIn('synthetic',answer)
        self.assertEqual(calls[0].full_url,'http://127.0.0.1:11434/api/chat')
        body=json.loads(calls[0].data)
        self.assertNotIn('tools',body)
        self.assertEqual(body['keep_alive'],0)
        self.assertEqual(len(body['messages'][-1]['images']),1)
        image.close()

    def test_missing_vision_model_refuses_without_cloud_or_image_upload(self):
        from PIL import Image
        image=Image.new('RGB',(120,80),'navy');transport=Mock()
        with patch('asher.brain.providers.OllamaProvider.discover',return_value={'local_weights':False}):
            with self.assertRaises(ValueError):analyze_image(image,'Describe.',transport=transport)
        transport.assert_not_called();image.close()

    def test_credential_title_is_blocked_before_capture(self):
        native=SimpleNamespace(desktop_guard=Mock(),_process_identity=Mock(return_value=123))
        with patch('asher.tools.uia_native.NativeUIA',return_value=native), \
             patch('asher.personal.screen.visible_windows',return_value=[(45,'.env — Voice AI — Visual Studio Code')]):
            with self.assertRaises(PermissionError):identity(45)

    def test_password_control_is_refused_without_reading_text_or_capturing(self):
        from asher.personal.screen import capture_window
        control=SimpleNamespace(element_info=SimpleNamespace(element=SimpleNamespace(CurrentIsPassword=True)),window_text=Mock())
        desktop=SimpleNamespace(window=lambda **kwargs:SimpleNamespace(descendants=lambda **kw:[control]))
        with patch('pywinauto.Desktop',return_value=desktop),patch('PIL.ImageGrab.grab') as capture:
            with self.assertRaises(PermissionError):capture_window(45)
            capture.assert_not_called();control.window_text.assert_not_called()

    def test_changed_window_and_missing_device_proof_cannot_capture(self):
        with tempfile.TemporaryDirectory() as temp:
            c=CompanionController(replace(AsherConfig.load(temp),dry_run=False),strong_authenticator=FixtureAuth())
            try:
                s=c.create_owner_session()
                selected={'window_handle':45,'pid':22,'birth':111}
                with patch('asher.personal.screen.identity',return_value=selected),patch('asher.personal.screen.capture_window') as capture:
                    pending=c.handle_text('look at window 45: Describe this public demo.',s)
                    self.assertEqual(pending.outcome,ActionOutcome.WAITING_OWNER)
                    capture.assert_not_called()
                    reply=c.approve(pending.confirmation_id,s,device_authenticated=False)
                    self.assertEqual(reply.outcome,ActionOutcome.WAITING_OWNER)
                    capture.assert_not_called()
                current=c.loop.active.waiting_confirmation_id
                with patch('asher.personal.screen.identity',return_value={**selected,'pid':99}),patch('asher.personal.screen.capture_window') as capture:
                    reply=c.approve(current,s,device_authenticated=True)
                    self.assertEqual(reply.outcome,ActionOutcome.FAILED)
                    capture.assert_not_called()
            finally:c.close()


if __name__=='__main__':unittest.main()
