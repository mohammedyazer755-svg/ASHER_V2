"""Bounded local release measurements; temporary profile, aggregate output only.

soak: real Qt main window + deterministic dry-run jobs; no microphone/models.
voice: opt-in microphone -> local ASR -> fixed clock dry run -> local SAPI.
First-word callback is a software playback proxy, not acoustic loopback latency.
"""
from collections import deque
from dataclasses import replace
from pathlib import Path
import argparse
import ctypes as C
from ctypes import wintypes as W
import json
import math
import os
import platform
import sys
import tempfile
import threading
import time
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def summary(values):
    ordered = sorted(values)
    if not ordered: return {'count': 0}
    return {'count': len(ordered), 'p50': ordered[math.ceil(len(ordered) * .5) - 1],
            'p95': ordered[math.ceil(len(ordered) * .95) - 1], 'max': ordered[-1]}


def resources():
    class Counters(C.Structure):
        _fields_ = [('cb', W.DWORD), ('faults', W.DWORD)] + [(name, C.c_size_t) for name in
            ('peak_working_set', 'working_set', 'peak_paged_pool', 'paged_pool', 'peak_nonpaged_pool',
             'nonpaged_pool', 'pagefile', 'peak_pagefile', 'private_bytes')]
    kernel = C.WinDLL('kernel32', use_last_error=True)
    kernel.GetCurrentProcess.restype = W.HANDLE
    handle = kernel.GetCurrentProcess()
    counts, handles = Counters(), W.DWORD()
    counts.cb = C.sizeof(counts)
    psapi = C.WinDLL('psapi', use_last_error=True)
    psapi.GetProcessMemoryInfo.argtypes = [W.HANDLE, C.POINTER(Counters), W.DWORD]
    kernel.GetProcessHandleCount.argtypes = [W.HANDLE, C.POINTER(W.DWORD)]
    if not psapi.GetProcessMemoryInfo(handle, C.byref(counts), counts.cb) or not kernel.GetProcessHandleCount(handle, C.byref(handles)):
        raise OSError('Process resource query unavailable')
    return {'working_set_bytes': counts.working_set, 'private_bytes': counts.private_bytes,
            'handles': handles.value, 'cpu_seconds': time.process_time()}


def foreground():
    user = C.WinDLL('user32', use_last_error=True)
    user.GetForegroundWindow.restype = W.HWND
    user.GetWindowThreadProcessId.argtypes = [W.HWND, C.POINTER(W.DWORD)]
    first, pid = user.GetForegroundWindow(), W.DWORD()
    if first: user.GetWindowThreadProcessId(first, C.byref(pid))
    return {'observed': bool(first and pid.value), 'identity_stable': bool(first and first == user.GetForegroundWindow())}


def soak(args, controller):
    from PySide6.QtCore import QTimer
    from asher.ui.app import create_application
    from asher.ui.companion_adapter import CompanionDesktopController
    # Do not warm/load audio devices or models during resource-only measurements.
    adapter = CompanionDesktopController(controller)
    app, window = create_application(['asher-release-soak'], controller=adapter)
    ticks, job_ms, samples = deque(maxlen=1000), deque(maxlen=1000), deque(maxlen=1000)
    stopped, worker_done = threading.Event(), threading.Event()
    count = {'jobs': 0, 'failed': 0, 'heartbeats': 0}
    initial = resources()
    started, last_tick = time.monotonic(), [time.monotonic()]
    session = [controller.create_owner_session()]
    def work():
        try:
            while not stopped.is_set():
                if controller.desktop_blocked:
                    count['failed'] += 1
                    return
                if controller.sessions.get(session[0].session_id) is None:
                    session[0] = controller.create_owner_session()
                before = time.perf_counter()
                reply = controller.handle_text('what time is it', session[0])
                results = [u.result for u in reply.updates if u.result is not None]
                count['jobs'] += 1
                count['failed'] += int(not results or not all(r.success for r in results))
                job_ms.append(round((time.perf_counter() - before) * 1000, 3))
                if stopped.wait(args.interval): return
        except Exception:
            count['failed'] += 1
        finally:
            worker_done.set()
    worker = threading.Thread(target=work, name='release-soak-job', daemon=True)
    timer = QTimer()
    def tick():
        now = time.monotonic()
        ticks.append(round(max(0, now - last_tick[0] - .1) * 1000, 3))
        last_tick[0] = now
        count['heartbeats'] += 1
        if count['heartbeats'] % 10 == 0: samples.append(resources())
        if now - started >= args.seconds or controller.desktop_blocked or worker_done.is_set():
            app.quit()
    timer.timeout.connect(tick)
    timer.start(100)
    window.show()
    worker.start()
    try:
        app.exec()
    finally:
        timer.stop()
        stopped.set()
        worker.join(5)
        adapter.close()
        window.close()
        app.processEvents()
    final = resources()
    elapsed = time.monotonic() - started
    return {'scope': 'real Qt main-window heartbeat + dry-run deterministic jobs; current process only',
            'elapsed_seconds': round(elapsed, 3), 'requested_seconds': args.seconds,
            'eight_hour_gate': 'EXECUTED' if args.seconds >= 28800 and elapsed >= 28800 else 'NOT RUN (short smoke only)',
            'qt_platform': os.getenv('QT_QPA_PLATFORM', 'default'), 'counts': count,
            'heartbeat_lateness_ms_last_1000': summary(ticks), 'job_ms_last_1000': summary(job_ms),
            'resources_initial': initial, 'resources_final': final,
            'private_bytes_growth': final['private_bytes'] - initial['private_bytes'],
            'retained_resource_samples': len(samples), 'worker_stopped': not worker.is_alive(),
            'foreground_readback': foreground(),
            'passed': elapsed >= args.seconds and count['jobs'] > 0 and count['failed'] == 0 and not worker.is_alive()}


def voice(args, controller):
    if not args.microphone:
        raise ValueError('Voice benchmark requires explicit --microphone opt-in')
    import numpy as np
    import sounddevice as sd
    from faster_whisper import WhisperModel
    from asher.voice.transcription import FasterWhisperTranscriber, TranscriptionConfig
    from asher.voice.playback import PlaybackMeter
    from asher.voice.tts import TTSManager, SapiSpeechProvider
    transcriber = FasterWhisperTranscriber(TranscriptionConfig(model_size=args.model),
        model_factory=lambda name, **kw: WhisperModel(name, local_files_only=True, **kw))
    transcriber.load()  # fail before opening mic if optional weights are absent; never download
    tts = TTSManager(selected_profile='asher_male')
    tts.register_provider('sapi', SapiSpeechProvider())
    class FirstWord(PlaybackMeter):
        first = None
        def word(self, text, speed=1.0):
            if self.first is None: self.first = time.perf_counter()
            super().word(text, speed)
    timings = []
    session = controller.create_owner_session()
    try:
        for _ in range(args.turns):
            input('Press Enter, then say only "what time is it" during the next four seconds: ')
            if controller.desktop_blocked: raise PermissionError('Desktop unavailable')
            meter = FirstWord()
            tts.playback = meter
            start = time.perf_counter()
            audio = sd.rec(64000, samplerate=16000, channels=1, dtype='float32', blocking=True)
            captured = time.perf_counter()
            result = transcriber.transcribe(np.asarray(audio).reshape(-1))
            audio = None  # no recordings/transcripts saved
            decoded = time.perf_counter()
            canonical = result.normalized_text.lower().strip(' .?!')
            if canonical != 'what time is it':
                raise ValueError('Fixed benchmark phrase was not recognized; no command dispatched')
            reply = controller.handle_text('what time is it', session)
            handle = tts.speak_async(reply.text)
            if not handle.result(30).success or meter.first is None:
                raise RuntimeError('Local playback callback unavailable')
            timings.append({'capture_ms': (captured-start)*1000, 'asr_ms': (decoded-captured)*1000,
                            'capture_start_to_first_word_ms': (meter.first-start)*1000,
                            'capture_end_to_first_word_ms': (meter.first-captured)*1000})
    finally:
        sd.stop()
        tts.close()
        transcriber.unload()
    return {'passed': bool(timings), 'scope': 'controlled fixed phrase, dry-run clock; first-word software callback, not acoustic latency',
            'turns': len(timings), 'metrics': {key: summary([t[key] for t in timings]) for key in timings[0]}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('soak', 'voice'))
    parser.add_argument('--seconds', type=float, default=60)
    parser.add_argument('--interval', type=float, default=5)
    parser.add_argument('--turns', type=int, default=3)
    parser.add_argument('--model', default='distil-large-v3')
    parser.add_argument('--microphone', action='store_true')
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    if not 1 <= args.seconds <= 28800 or not 1 <= args.interval <= 60 or not 1 <= args.turns <= 20:
        parser.error('Bounded budgets required: seconds 1..28800, interval 1..60, turns 1..20')
    if os.name != 'nt': parser.error('Windows-only measurements')
    if args.output.exists(): parser.error('Choose a new output file')
    from asher.agent.controller import CompanionController
    from asher.config import AsherConfig
    report = {'schema_version': 1, 'os': platform.platform(), 'python': platform.python_version(), 'mode': args.mode}
    with tempfile.TemporaryDirectory(prefix='asher-release-bench-') as directory:
        controller = CompanionController(replace(AsherConfig.load(directory), dry_run=True, reasoning_mode='offline_only', allow_cloud_reasoning=False))
        try:
            monitor = controller.start_session_monitor()
            if not monitor.registered or controller.desktop_blocked: raise PermissionError('Interactive Windows session unavailable')
            report.update((soak if args.mode == 'soak' else voice)(args, controller))
        except (Exception, KeyboardInterrupt) as error:
            report.update(passed=False, error_type=type(error).__name__)
        finally:
            controller.close()
    args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print('Release measurement passed:', report['passed'])
    return 0 if report['passed'] else 1


if __name__ == '__main__': raise SystemExit(main())
