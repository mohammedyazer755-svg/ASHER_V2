"""Optional local Kokoro speech through ASHER's existing cancellable TTS manager."""
from __future__ import annotations
import os
from pathlib import Path
import re
import threading


class KokoroSpeechProvider:
    name='kokoro';online=False

    def __init__(self,model_root=None,*,engine_factory=None,stream_factory=None):
        from asher.paths import RuntimePaths
        self.root=Path(model_root or os.getenv('ASHER_KOKORO_DIR') or RuntimePaths.discover().models/'kokoro')
        self._factory=engine_factory;self._streams=stream_factory
        self._engine=None;self._stream=None;self._lock=threading.Lock();self._meter=None

    def set_playback_meter(self,meter):self._meter=meter

    def engine(self):
        if self._engine is None:
            if self._factory:self._engine=self._factory()
            else:
                from asher.voice.tts import TTSUnavailableError
                model=self.root/'kokoro-v1.0.onnx';voices=self.root/'voices-v1.0.bin'
                if not model.is_file() or not voices.is_file():raise TTSUnavailableError('Local neural voice weights are missing; Windows female fallback remains available.')
                try:
                    from kokoro_onnx import Kokoro
                    import onnxruntime as ort
                    options=ort.SessionOptions();options.intra_op_num_threads=2;options.inter_op_num_threads=1
                    session=ort.InferenceSession(str(model),sess_options=options,providers=['CPUExecutionProvider'])
                    self._engine=Kokoro.from_session(session,str(voices))
                except ImportError as error:raise TTSUnavailableError('Install requirements-personal.txt for the optional local voice.') from error
        return self._engine

    @staticmethod
    def chunks(text):
        # Bound work before the next cancellation check; no acoustic identity model.
        for sentence in re.split(r'(?<=[.!?])\s+|\n+',text):
            while sentence:
                end=min(240,len(sentence))
                if end<len(sentence):end=sentence.rfind(' ',0,end) or end
                yield sentence[:end];sentence=sentence[end:].lstrip()

    def speak(self,text,profile,stop_event):
        import numpy as np
        import sounddevice as sd
        if stop_event.is_set():return
        engine=self.engine()
        for chunk in self.chunks(text):
            if stop_event.is_set():return
            samples,rate=engine.create(chunk,voice=profile.voice_id or 'af_heart',speed=profile.speed,lang='en-us')
            if rate!=24000:raise ValueError('Kokoro returned an unexpected sample rate.')
            self.play_samples(samples,rate,profile,stop_event)

    def play_samples(self,samples,rate,profile,stop_event):
        import numpy as np
        import sounddevice as sd
        samples=np.asarray(samples,dtype='float32').reshape(-1)
        if rate not in {16000,22050,24000,44100,48000} or not 0<len(samples)<=rate*30 or not np.isfinite(samples).all():
            raise ValueError('Neural voice returned invalid audio.')
        if stop_event.is_set():return
        position=0;finished=threading.Event()
        def callback(output,frames,timing,status):
            nonlocal position
            output.fill(0)
            if stop_event.is_set():raise sd.CallbackStop
            count=min(frames,len(samples)-position)
            output[:count,0]=samples[position:position+count]*profile.volume
            position+=count
            if position>=len(samples):raise sd.CallbackStop
        factory=self._streams or sd.OutputStream
        stream=factory(samplerate=rate,channels=1,dtype='float32',callback=callback,finished_callback=finished.set)
        with self._lock:self._stream=stream
        try:
            if self._meter:self._meter.start_pcm(samples,rate)
            with stream:
                while not finished.wait(.025):
                    if stop_event.is_set():stream.abort();return
        finally:
            if self._meter:self._meter.reset()
            with self._lock:
                if self._stream is stream:self._stream=None

    def stop(self):
        with self._lock:stream=self._stream
        if stream is not None:stream.abort()
