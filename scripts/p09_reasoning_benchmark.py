"""Local-only, synthetic-input routing/model benchmark. Never downloads weights."""
import argparse
from dataclasses import asdict
from datetime import datetime, timezone
import ctypes
import gc
import hashlib
import json
import math
from pathlib import Path
import platform
import statistics
import subprocess
import sys
import tempfile
import threading
import time
import wave

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asher.agent.controller import CompanionController
from asher.brain.providers import OllamaProvider
from asher.config import AsherConfig
from benchmark_flagship import local_json, synthetic_audio

PROMPT = 'Explain why binary search is faster than linear search in two concise sentences.'


def public_pcm(path):
    """Use the existing ASR array interface, independent of file-decoder plugins."""
    import numpy as np
    with wave.open(str(path), 'rb') as source:
        if source.getsampwidth() != 2:
            raise ValueError('Benchmark requires PCM16 WAV')
        rate, channels = source.getframerate(), source.getnchannels()
        samples = np.frombuffer(source.readframes(source.getnframes()), dtype='<i2').astype(np.float32) / 32768
    if channels > 1:
        samples = samples.reshape(-1, channels).mean(axis=1)
    if rate != 16000:
        positions = np.arange(round(len(samples) * 16000 / rate)) * rate / 16000
        samples = np.interp(positions, np.arange(len(samples)), samples).astype(np.float32)
    return samples


def summary(values):
    if not values:
        return None
    ordered = sorted(values)
    return {'samples': values, 'p50': round(statistics.median(values), 3),
            'p95': round(ordered[max(0, math.ceil(.95 * len(ordered)) - 1)], 3),
            'p95_method': 'nearest rank; small sample, not a reliability guarantee'}


def result_code(report, speech_requested):
    if not all(entry.get('status') == 'measured' for entry in report['models']):
        return 1
    if speech_requested and not all(entry.get('speech_contention', {}).get('status') == 'measured' for entry in report['models']):
        return 2
    return 0


def resources():
    value = {}
    if sys.platform == 'win32':
        class Memory(ctypes.Structure):
            _fields_ = [('length', ctypes.c_ulong), ('load', ctypes.c_ulong)] + [
                (name, ctypes.c_ulonglong) for name in ('total', 'available', 'page_total', 'page_available',
                                                      'virtual_total', 'virtual_available', 'extended')]
        memory = Memory()
        memory.length = ctypes.sizeof(memory)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory)):
            value.update(machine_ram_total_mb=round(memory.total / 2**20, 1),
                         machine_ram_used_mb=round((memory.total - memory.available) / 2**20, 1))
    try:
        gpu = subprocess.run(['nvidia-smi', '--query-gpu=name,memory.total,memory.used,driver_version',
                              '--format=csv,noheader,nounits'], capture_output=True, text=True, timeout=3, check=True)
        name, total, used, driver = gpu.stdout.strip().split(', ')
        value.update(gpu=name, gpu_total_mb=int(total), gpu_used_mb=int(used), driver=driver)
    except (OSError, ValueError, subprocess.SubprocessError):
        value['gpu'] = 'unavailable'
    return value


def measured(call):
    samples = [resources()]
    stop = threading.Event()
    def sample():
        while not stop.wait(.5):
            samples.append(resources())
    worker = threading.Thread(target=sample, daemon=True)
    worker.start()
    started = time.perf_counter()
    try:
        result = call()
    finally:
        wall_ms = round((time.perf_counter() - started) * 1000, 3)
        stop.set()
        worker.join(4)
        samples.append(resources())
    peak = {name: max(sample[name] for sample in samples if name in sample)
            for name in ('machine_ram_used_mb', 'gpu_used_mb') if any(name in sample for sample in samples)}
    return result, {'wall_ms': wall_ms, 'resource_samples': len(samples), 'whole_machine_peak': peak}


def run_model(model, registry, repetitions, audio, speech, timeout):
    provider = OllamaProvider(model=model, timeout=timeout)
    manifest = provider.discover()
    if not manifest['local_weights']:
        return {'status': 'not_run', 'reason': 'Installed local weights required', 'capabilities': manifest}
    report = {'model': model, 'status': 'measured', 'capabilities': manifest,
              'context': 8192, 'max_generated_tokens': 700, 'think': False, 'warm': []}
    local_json('/api/generate', {'model': model, 'keep_alive': 0}, timeout=timeout)
    report['cold_confirmed_unloaded'] = all(m['name'] != model for m in local_json('/api/ps')['models'])
    def turn():
        plan = provider.plan(PROMPT, context={}, tool_schemas=[], registry=registry)
        if plan.steps or not plan.response.strip():
            raise RuntimeError('Conversation schema contract failed')
        return plan
    for index in range(repetitions + 1):
        plan, sample = measured(turn)
        sample['stages_ms'] = plan.route.stages_ms
        sample['usage'] = plan.route.usage
        sample['response_sha256'] = hashlib.sha256(plan.response.encode()).hexdigest()
        sample['response_chars'] = len(plan.response)
        sample['schema_valid'] = True
        if index == 0:
            report['cold'] = sample
        else:
            report['warm'].append(sample)
        print(json.dumps({'model': model, 'sample': index, 'wall_ms': sample['wall_ms']}), flush=True)
    report['warm_wall_ms'] = summary([sample['wall_ms'] for sample in report['warm']])
    report['loaded_model_allocation'] = [
        {key: item.get(key) for key in ('name', 'size', 'size_vram', 'context_length')}
        for item in local_json('/api/ps')['models'] if item['name'] == model]
    report['speech_contention'] = {'status': 'not_run', 'reason': 'Use --speech for synthetic cached-model contention'}
    if speech:
        transcriber = None
        try:
            from faster_whisper import WhisperModel
            from asher.voice.transcription import FasterWhisperTranscriber, TranscriptionConfig
            transcriber = FasterWhisperTranscriber(TranscriptionConfig(model_size='distil-large-v3', device='auto'),
                model_factory=lambda name, **kwargs: WhisperModel(name, local_files_only=True, **kwargs))
            started = time.perf_counter()
            transcriber.load()
            load_ms = round((time.perf_counter() - started) * 1000, 3)
            pcm = public_pcm(audio)
            baseline = transcriber.transcribe(pcm)
            if not baseline.normalized_text.strip():
                raise RuntimeError('Synthetic speech produced no transcript')
            times, errors = [], []
            stop = threading.Event()
            entered = threading.Event()
            def decode():
                try:
                    for _ in range(12):
                        if stop.is_set():
                            break
                        entered.set()
                        started = time.perf_counter()
                        result = transcriber.transcribe(pcm)
                        if not result.normalized_text.strip():
                            raise RuntimeError('Synthetic speech produced no transcript')
                        times.append(round((time.perf_counter() - started) * 1000, 3))
                except Exception as error:
                    errors.append(type(error).__name__)
            worker = threading.Thread(target=decode, daemon=True)
            worker.start()
            entered.wait(3)
            try:
                _, contention = measured(turn)
            finally:
                stop.set()
                worker.join(30)
            if worker.is_alive():
                raise RuntimeError('Speech worker did not stop within budget')
            report['speech_contention'] = {'status': 'measured' if times and not errors else 'partial',
                'speech_model': 'distil-large-v3', 'device': transcriber.active_device,
                'input': 'Public WAV decoded by stdlib wave, linear-resampled to mono float32 PCM at 16 kHz',
                'speech_model_load_ms': load_ms, 'speech_first_decode_ms': baseline.latency_ms,
                'simultaneous_ollama': contention, 'speech_decode_ms': summary(times), 'errors': errors,
                'scope': 'Synthetic cached ASR overlapping reasoning; no microphone/wake/WER or live TTS playback trial'}
        except Exception as error:
            report['speech_contention'] = {'status': 'unavailable', 'error_type': type(error).__name__,
                                            'reason': 'Cached speech model/runtime or resource gate; no downloads or engine replacement'}
        finally:
            if transcriber:
                transcriber.unload()
            gc.collect()
    local_json('/api/generate', {'model': model, 'keep_alive': 0}, timeout=timeout)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--models', nargs='+', default=['qwen3.5:9b', 'qwen2.5:3b'])
    parser.add_argument('--repetitions', type=int, default=3)
    parser.add_argument('--timeout', type=float, default=90)
    parser.add_argument('--speech', action='store_true')
    parser.add_argument('--output', type=Path, default=Path('docs/benchmarks/p09_local_comparison.json'))
    args = parser.parse_args()
    if not 1 <= args.repetitions <= 5 or not 0 < args.timeout <= 120 or len(args.models) > 2:
        parser.error('Use 1–5 repetitions, 1–2 installed models and a timeout <=120 seconds')
    report = {'schema_version': 1, 'measured_at_utc': datetime.now(timezone.utc).isoformat(),
        'platform': platform.platform(), 'python': platform.python_version(), 'hardware': resources(),
        'prompt': PROMPT, 'scope': 'Synthetic isolated provider schema/latency and optional ASR contention; no general quality score',
        'repetitions': args.repetitions, 'ollama_version': local_json('/api/version')['version'], 'models': []}
    with tempfile.TemporaryDirectory(prefix='asher-p09-benchmark-') as temporary:
        root = Path(temporary)
        controller = CompanionController(AsherConfig.load(root / 'runtime'))
        tasks = ('open Calculator', 'what time is it', 'volume up', 'search Google for binary search', 'list windows')
        deterministic = []
        for text in tasks:
            started = time.perf_counter()
            plan = controller.planner.plan(text)
            deterministic.append({'task': text, 'provider': plan.provider, 'ms': round((time.perf_counter() - started) * 1000, 3),
                                  'tools': [step.call.tool_name for step in plan.steps]})
        report['deterministic_planning_only'] = deterministic
        audio = root / 'public-phrase.wav'
        if args.speech:
            report['synthetic_voice'] = synthetic_audio(audio)
            report['audio_sha256'] = hashlib.sha256(audio.read_bytes()).hexdigest()
        for model in args.models:
            try:
                entry = run_model(model, controller.registry, args.repetitions, audio, args.speech, args.timeout)
            except Exception as error:
                entry = {'model': model, 'status': 'failed', 'error_type': type(error).__name__,
                         'reason': 'Provider request/schema/resource failed; inspect local runtime without claiming a measurement'}
            report['models'].append(entry)
            args.output.parent.mkdir(parents=True, exist_ok=True)
            args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print('Report: ' + str(args.output), flush=True)
    return result_code(report, args.speech)


if __name__ == '__main__':
    raise SystemExit(main())
