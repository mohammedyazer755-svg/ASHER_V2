"""Local bilingual routing. Text/audio use owned pipes/RAM, never a cloud API."""
from __future__ import annotations
import base64
import json
import os
from pathlib import Path
import subprocess
import sys
import threading
import time

from asher.voice.languages import has_tamil
from asher.voice.neural_tts import KokoroSpeechProvider


class BilingualSpeechProvider:
    name='bilingual_local';online=False

    def __init__(self,model_root=None,*,english=None,worker_factory=None,player=None):
        from asher.paths import RuntimePaths
        root=Path(model_root or RuntimePaths.discover().models/'kokoro')
        self.models=root.parent
        self.english=english or KokoroSpeechProvider(root)
        self.player=player or KokoroSpeechProvider(root)
        self._factory=worker_factory or subprocess.Popen
        self._worker=None;self._lock=threading.Lock();self.last_backend='not_used'

    def set_playback_meter(self,meter):
        self.english.set_playback_meter(meter);self.player.set_playback_meter(meter)

    def readiness(self):
        python=self.models/'tamil-worker'/('Scripts/python.exe' if os.name=='nt' else 'bin/python')
        weights=self.models/'indic-parler-tts'
        manifest=weights/'asher-model-manifest.json'
        ready=python.is_file() and manifest.is_file() and any(weights.glob('*.safetensors'))
        return {'neural_ready':ready,'neural_acceptance':'OWNER_TRIALS_REQUIRED',
                'backend':'indic_parler' if ready else 'espeak_basic',
                'notice':'Basic Tamil speech is robotic; it is not the neural voice acceptance gate.'}

    def speak(self,text,profile,stop_event):
        from asher.voice.tts import TTSLanguageUnavailable
        if not has_tamil(text):
            self.last_backend='kokoro_english';return self.english.speak(text,profile,stop_event)
        neural=self.readiness()['neural_ready']
        python=self.models/'tamil-worker'/('Scripts/python.exe' if os.name=='nt' else 'bin/python') if neural else Path(sys.executable)
        for chunk in KokoroSpeechProvider.chunks(text):
            if stop_event.is_set():return
            payload=json.dumps({'text':chunk,'speed':profile.speed,'backend':'neural' if neural else 'basic',
                                'model':str(self.models/'indic-parler-tts')},ensure_ascii=True).encode()
            environment={key:os.environ[key] for key in ('SYSTEMROOT','WINDIR','TEMP','TMP','PATH','LOCALAPPDATA','APPDATA','USERPROFILE') if key in os.environ}
            environment.update(HF_HUB_OFFLINE='1',TRANSFORMERS_OFFLINE='1',HF_HUB_DISABLE_TELEMETRY='1',
                PYTHONUTF8='1',DO_NOT_TRACK='1',PYTHONPATH=str(Path(__file__).resolve().parents[2]))
            process=self._factory([str(python),'-B','-m','asher.voice.tamil_worker'],stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                stderr=subprocess.DEVNULL,env=environment,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
            with self._lock:self._worker=process
            started=time.monotonic();pending=payload
            try:
                while True:
                    if stop_event.is_set():process.terminate();return
                    if time.monotonic()-started>90:raise TimeoutError('Local Tamil speech exceeded its time budget.')
                    try:
                        output,_=process.communicate(input=pending,timeout=.05);break
                    except subprocess.TimeoutExpired:pending=None
                if process.returncode or len(output)>8*1024*1024:
                    raise TTSLanguageUnavailable('Tamil voice failed locally; text remains available. Run the Tamil voice setup/check.')
                data=json.loads(output)
                if not data.get('ok'):raise TTSLanguageUnavailable('The local Tamil speech engine is unavailable; text remains available.')
                import numpy as np
                raw=base64.b64decode(data['pcm'],validate=True)
                if len(raw)>6*1024*1024:raise ValueError('Tamil audio exceeded its budget.')
                samples=np.frombuffer(raw,dtype='<f4')
                self.last_backend=data['backend']
                self.player.play_samples(samples,int(data['rate']),profile,stop_event)
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:process.wait(timeout=1)
                    except subprocess.TimeoutExpired:process.kill();process.wait(timeout=1)
                with self._lock:
                    if self._worker is process:self._worker=None

    def stop(self):
        self.english.stop();self.player.stop()
        with self._lock:process=self._worker
        if process is not None and process.poll() is None:process.terminate()
