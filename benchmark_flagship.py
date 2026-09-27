"""Local provider microbenchmarks; no private audio/text is saved in the report."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import importlib.metadata
import json
import platform
from pathlib import Path
import statistics
import subprocess
import tempfile
import time
import urllib.request
import wave

SYNTHETIC_TEXT = 'Hey Asher, explain why binary search is faster than a linear search.'
PROMPT = 'Explain why binary search is faster than linear search in three concise sentences.'


def summarize(values):
    return {'samples': values, 'median': statistics.median(values), 'min': min(values), 'max': max(values)}


def local_json(path, body=None, timeout=120):
    request = urllib.request.Request('http://127.0.0.1:11434' + path,
        data=None if body is None else json.dumps(body).encode('utf-8'),
        headers={'Content-Type': 'application/json'})
    # This benchmark never forwards prompts through environment HTTP proxies.
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=timeout) as response:
        return json.load(response)


def synthetic_audio(path):
    from comtypes.client import CreateObject
    voice = CreateObject('SAPI.SpVoice')
    stream = CreateObject('SAPI.SpFileStream')
    voice_name = voice.Voice.GetDescription()
    stream.Open(str(path), 3, False)
    try:
        voice.AudioOutputStream = stream
        voice.Speak(SYNTHETIC_TEXT)
    finally:
        stream.Close()
    return voice_name


def whisper_benchmark(audio, model, device, repetitions):
    from faster_whisper import WhisperModel
    from asher.voice.transcription import FasterWhisperTranscriber, TranscriptionConfig
    config = TranscriptionConfig(model_size=model, device=device)
    transcriber = FasterWhisperTranscriber(config, model_factory=lambda name, **kwargs:
        WhisperModel(name, local_files_only=True, **kwargs))
    started = time.perf_counter()
    try:
        transcriber.load()
        load_ms = (time.perf_counter() - started) * 1000
        warmup = transcriber.transcribe(str(audio))
        values = []
        for _ in range(repetitions):
            started = time.perf_counter()
            result = transcriber.transcribe(str(audio))
            elapsed = (time.perf_counter() - started) * 1000
            if not result.normalized_text.strip():
                raise RuntimeError('No transcription produced')
            values.append(round(elapsed, 3))
        return {'status': 'measured', 'model': model, 'device': transcriber.active_device,
                'compute_type': config.cuda_compute_type if transcriber.active_device == 'cuda' else config.cpu_compute_type,
                'beam_size': config.beam_size, 'model_load_ms': round(load_ms, 3),
                'warmup_decode_ms': round(warmup.latency_ms, 3), 'warm_transcription_ms': summarize(values)}
    finally:
        transcriber.unload()


def ollama_benchmark(model, repetitions, timeout):
    tags = local_json('/api/tags', timeout=10)['models']
    entry = next((item for item in tags if item['name'] == model), None)
    if entry is None:
        raise RuntimeError('Required local model is missing')
    body = {'model': model, 'messages': [{'role': 'user', 'content': PROMPT}],
            'stream': False, 'think': False, 'options': {'temperature': 0, 'num_predict': 128, 'num_ctx': 8192}}
    first_start = time.perf_counter()
    first = local_json('/api/chat', body, timeout)
    first_wall = (time.perf_counter() - first_start) * 1000
    samples, walls, token_counts, durations = [], [], [], []
    for _ in range(repetitions):
        started = time.perf_counter()
        payload = local_json('/api/chat', body, timeout)
        walls.append(round((time.perf_counter() - started) * 1000, 3))
        if not payload.get('done') or not payload.get('message', {}).get('content', '').strip():
            raise RuntimeError('Incomplete or empty local model response')
        count, duration = payload['eval_count'], payload['eval_duration']
        if count <= 0 or duration <= 0:
            raise RuntimeError('Missing positive inference counters')
        token_counts.append(count); durations.append(duration)
        samples.append(round(count / (duration / 1e9), 3))
    return {'status': 'measured', 'model': model, 'model_digest': entry['digest'],
            'ollama_version': local_json('/api/version', timeout=10)['version'],
            'num_ctx': 8192, 'num_predict': 128, 'think': False,
            'first_request_wall_ms': round(first_wall, 3), 'first_load_duration_ns': first.get('load_duration'),
            'warm_generation_tokens_per_second': summarize(samples), 'warm_request_wall_ms': summarize(walls),
            'eval_count': token_counts, 'eval_duration_ns': durations}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--audio', type=Path)
    source.add_argument('--synthetic', action='store_true', help='Generate a public phrase with local Windows SAPI')
    parser.add_argument('--whisper-model', default='distil-large-v3')
    parser.add_argument('--device', choices=('auto', 'cpu', 'cuda'), default='auto')
    parser.add_argument('--ollama-model', default='qwen3.5:9b')
    parser.add_argument('--repetitions', type=int, default=3)
    parser.add_argument('--timeout', type=float, default=120)
    parser.add_argument('--output', type=Path, default=Path('docs/benchmarks/local_phase5.json'))
    args = parser.parse_args(argv)
    if not 1 <= args.repetitions <= 20 or not 0 < args.timeout <= 600:
        parser.error('Use 1–20 repetitions and a timeout between 0 and 600 seconds.')
    report = {'schema_version': 1, 'measured_at_utc': datetime.now(timezone.utc).isoformat(),
              'python': platform.python_version(), 'os': platform.platform(),
              'scope': 'Provider microbenchmarks, not microphone-to-reply latency or accuracy.',
              'repetitions': args.repetitions, 'synthetic_phrase': SYNTHETIC_TEXT if args.synthetic else None,
              'ollama_prompt': PROMPT}
    try:
        report['gpu'] = subprocess.run(['nvidia-smi', '--query-gpu=name,memory.total,driver_version',
            '--format=csv,noheader'], capture_output=True, text=True, timeout=10, check=True).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        report['gpu'] = 'unavailable; CPU benchmark supported'
    report['packages'] = {}
    for package in ('faster-whisper', 'ctranslate2', 'numpy'):
        try: report['packages'][package] = importlib.metadata.version(package)
        except importlib.metadata.PackageNotFoundError: report['packages'][package] = 'not installed'
    with tempfile.TemporaryDirectory(prefix='asher-public-benchmark-') as directory:
        audio = args.audio or Path(directory) / 'public-phrase.wav'
        try:
            if args.synthetic:
                report['synthetic_voice'] = synthetic_audio(audio)
            with wave.open(str(audio), 'rb') as recording:
                report['audio_seconds'] = recording.getnframes() / recording.getframerate()
                report['sample_rate_hz'] = recording.getframerate()
            report['audio_sha256'] = hashlib.sha256(audio.read_bytes()).hexdigest()
            report['whisper'] = whisper_benchmark(audio, args.whisper_model, args.device, args.repetitions)
        except Exception as error:
            report['whisper'] = {'status': 'unavailable', 'error_type': type(error).__name__,
                'note': 'Requires cached model weights, valid WAV audio, and compatible local speech libraries. No weights are downloaded.'}
        try: report['ollama'] = ollama_benchmark(args.ollama_model, args.repetitions, args.timeout)
        except Exception as error:
            report['ollama'] = {'status': 'unavailable', 'error_type': type(error).__name__,
                                'note': 'Requires local Ollama and the requested model; no remote provider is used.'}
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')
    print(json.dumps(report, indent=2, ensure_ascii=True))
    return 0 if all(report[k]['status'] == 'measured' for k in ('whisper', 'ollama')) else 1


if __name__ == '__main__':
    raise SystemExit(main())
