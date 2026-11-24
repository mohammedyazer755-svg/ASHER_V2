"""Presentation-only mouth envelope. Never used for authentication or microphone RMS.

SAPI: pulses from actual started-word callbacks (approximate articulation).
WAV: measured PCM envelope indexed to playback start (not phoneme alignment).
"""
from __future__ import annotations
import array
import math
import sys
import threading
import time
import wave

class PlaybackMeter:
    def __init__(self, clock=time.monotonic):
        self._clock = clock
        self._lock = threading.Lock()
        self.reset()

    def reset(self):
        with self._lock:
            self._start = 0.0
            self._duration = 0.0
            self._levels = ()

    def word(self, text, speed=1.0):
        with self._lock:
            self._start = self._clock()
            self._duration = max(0.10, min(0.65, len(text) * 0.055 / max(0.5, speed)))
            self._levels = ()

    def start_wav(self, path):
        try:
            with wave.open(str(path), 'rb') as stream:
                if stream.getsampwidth() != 2:
                    return
                rate, channels = stream.getframerate(), stream.getnchannels()
                levels = []
                while raw := stream.readframes(max(1, rate // 50)):
                    samples = array.array('h', raw)
                    if sys.byteorder != 'little':
                        samples.byteswap()
                    rms = math.sqrt(sum((s / 32768.0) ** 2 for s in samples) / max(1, len(samples)))
                    levels.append(min(1.0, rms * 7.0))
            with self._lock:
                self._levels = tuple(levels)
                self._start = self._clock()
                self._duration = len(levels) / 50
        except (OSError, wave.Error, ValueError):
            self.reset()

    @property
    def level(self):
        with self._lock:
            elapsed = self._clock() - self._start
            if not 0 <= elapsed < self._duration:
                return 0.0
            if self._levels:
                return self._levels[min(len(self._levels)-1, int(elapsed * 50))]
            return max(0.0, (0.25 + 0.65 * abs(math.sin(elapsed * 24))) * (1 - elapsed / self._duration))

    def start_pcm(self,samples,rate):
        stride=max(1,rate//50)
        levels=[]
        for offset in range(0,len(samples),stride):
            chunk=samples[offset:offset+stride]
            levels.append(min(1.,math.sqrt(sum(float(v)*float(v) for v in chunk)/max(1,len(chunk)))*7))
        with self._lock:
            self._levels=tuple(levels);self._start=self._clock();self._duration=len(samples)/rate
