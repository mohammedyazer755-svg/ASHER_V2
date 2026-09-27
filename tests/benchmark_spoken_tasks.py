"""End-to-end ASHER spoken task benchmark.

Dry-run mode uses a generated WAV and an injected deterministic transcription
model. It exercises ASHER's real planner, validated tools, and policy in
dry-run mode, while marking LLM TTFT and physical TTS playback as simulated or
not measured. Live mode consumes WAV files with matching ``.txt`` transcripts.
"""
from __future__ import annotations

import argparse
import json
import math
import statistics
import sys
import tempfile
import time
import wave
from array import array
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from asher.agent.controller import CompanionController
from asher.brain.plans import as_execution_plan
from asher.config import AsherConfig
from asher.core.cancellation import CancellationToken
from asher.core.requests import RequestContext, request_scope
from asher.security.strong_auth import StrongAuthResult
from asher.types import AuthMethod
from asher.voice.transcription import FasterWhisperTranscriber, TranscriptionConfig


class _VerifiedDevice:
    def verify(self, _prompt):
        return StrongAuthResult(True, "benchmark", "Benchmark auth adapter")


class _SyntheticModel:
    def __init__(self, command):
        self.command = command

    def transcribe(self, _audio, **_kwargs):
        segment = SimpleNamespace(text=self.command, start=0.0, end=1.0,
                                  avg_logprob=-0.05, no_speech_prob=0.0)
        info = SimpleNamespace(language="en", language_probability=1.0, duration=1.0)
        return [segment], info


def _synthetic_wav(destination: Path) -> None:
    rate = 16_000
    samples = array("h", (int(math.sin(2 * math.pi * 440 * index / rate) * 1200)
                           for index in range(rate)))
    with wave.open(str(destination), "wb") as writer:
        writer.setnchannels(1)
        writer.setsampwidth(2)
        writer.setframerate(rate)
        writer.writeframes(samples.tobytes())


def word_error_rate(reference: str, hypothesis: str) -> float:
    ref = reference.casefold().split()
    hyp = hypothesis.casefold().split()
    if not ref:
        return 0.0 if not hyp else 1.0
    previous = list(range(len(hyp) + 1))
    for row, word in enumerate(ref, 1):
        current = [row]
        for col, candidate in enumerate(hyp, 1):
            current.append(min(current[-1] + 1, previous[col] + 1,
                               previous[col - 1] + (word != candidate)))
        previous = current
    return previous[-1] / len(ref)


def _percentile(values, percentile):
    if not values:
        return None
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, math.ceil(percentile * len(ordered)) - 1))
    return round(ordered[index], 2)


def _benchmark(samples: list[tuple[Path, str]], *, dry_run: bool) -> dict:
    with tempfile.TemporaryDirectory(prefix="asher-spoken-benchmark-") as runtime:
        config = replace(AsherConfig.load(runtime), dry_run=dry_run)
        companion = CompanionController(config, strong_authenticator=_VerifiedDevice())
        companion.planner.openai = None if dry_run else companion.planner.openai
        companion.planner.ollama = None if dry_run else companion.planner.ollama
        session = companion.create_owner_session(AuthMethod.LOCAL_UI)
        transcriber = FasterWhisperTranscriber(
            TranscriptionConfig(model_size=config.whisper_model, device=config.whisper_device,
                                cuda_compute_type=config.whisper_compute_type),
            model_factory=(lambda _model, **_kwargs: _SyntheticModel("Open Calculator")) if dry_run else None,
            cuda_probe=(lambda: False) if dry_run else None,
        )
        stt_ms: list[float] = []
        ttft_ms: list[float] = []
        execution_ms: list[float] = []
        tts_ms: list[float] = []
        wers: list[float] = []
        successes = 0
        cancellation_token = CancellationToken()
        cancellation_notice = __import__("threading").Event()
        cancellation_token.add_callback(lambda _reason: cancellation_notice.set())
        cancel_started = time.perf_counter()
        cancellation_token.cancel("benchmark cancellation probe")
        cancellation_notice.wait(0.5)
        cancellation_ms = (time.perf_counter() - cancel_started) * 1000

        for audio_path, reference in samples:
            started = time.perf_counter()
            transcript = transcriber.transcribe(audio_path)
            stt_ms.append((time.perf_counter() - started) * 1000)
            command = transcript.normalized_text
            wers.append(word_error_rate(reference, command))
            first_token_at: list[float] = []
            planner_started = time.perf_counter()
            identity = str(uuid4())
            request = RequestContext(identity, CancellationToken())
            with request_scope(request):
                plan = companion.planner.plan(
                    command,
                    context={"session": session, "request_id": identity},
                    on_token=lambda _chunk: first_token_at.append(time.perf_counter()) if not first_token_at else None,
                )
                if first_token_at:
                    ttft_ms.append((first_token_at[0] - planner_started) * 1000)
                execution_started = time.perf_counter()
                updates = companion.loop.start(as_execution_plan(plan), session, dry_run=dry_run)
                execution_ms.append((time.perf_counter() - execution_started) * 1000)
            results = [item.result for item in updates if item.result is not None]
            success = bool(results) and all(result.success for result in results)
            speech = "Task completed." if success else "Task needs attention."
            speech_success = True
            if dry_run:
                # Report the benchmark path, without claiming audio reached a speaker.
                tts_ms.append(0.0)
            else:
                speech_started = time.perf_counter()
                from asher.voice.tts import get_default_tts
                try:
                    handle = get_default_tts().speak_async(speech, interrupt=True)
                    spoken = handle.wait(timeout=30)
                    speech_success = bool(spoken is not None and spoken.success)
                except Exception:
                    speech_success = False
                tts_ms.append((time.perf_counter() - speech_started) * 1000)
            successes += int(success and speech_success)

        return {
            "mode": "dry-run simulation" if dry_run else "live WAV benchmark",
            "samples": len(samples),
            "task_success_rate_percent": round(successes * 100 / max(1, len(samples)), 2),
            "word_error_rate_percent": round(statistics.mean(wers) * 100, 2) if wers else None,
            "latency_ms": {
                "stt_p50": _percentile(stt_ms, 0.50), "stt_p95": _percentile(stt_ms, 0.95),
                "llm_ttft_p50": _percentile(ttft_ms, 0.50), "llm_ttft_p95": _percentile(ttft_ms, 0.95),
                "execution_p50": _percentile(execution_ms, 0.50), "execution_p95": _percentile(execution_ms, 0.95),
                "tts_p50": _percentile(tts_ms, 0.50), "tts_p95": _percentile(tts_ms, 0.95),
                "cancellation_signal": round(cancellation_ms, 2),
            },
            "measurement_notes": {
                "llm_ttft": "not measured: dry run uses deterministic local planner" if dry_run and not ttft_ms else "first streamed planner response token; null means no streaming provider ran",
                "tts": "simulated; no sound was played" if dry_run else "local TTS playback duration",
                "cancellation": "local cancellation-token dispatch and callback latency; not a microphone or model shutdown measurement",
                "audio_input": "synthetic tonal WAV with injected transcript" if dry_run else "recorded WAV files",
            },
        }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Use a generated WAV and simulated STT/TTS; execute tools in dry-run mode")
    parser.add_argument("--audio-dir", type=Path, help="Directory of WAV samples; each WAV needs a same-name .txt reference transcript")
    args = parser.parse_args(argv)
    if args.dry_run:
        with tempfile.TemporaryDirectory(prefix="asher-sample-") as directory:
            sample = Path(directory) / "open_calculator.wav"
            _synthetic_wav(sample)
            report = _benchmark([(sample, "Open Calculator")], dry_run=True)
    else:
        if not args.audio_dir or not args.audio_dir.is_dir():
            parser.error("live mode requires --audio-dir containing WAV files and matching .txt transcripts")
        samples = []
        for audio in sorted(args.audio_dir.glob("*.wav")):
            reference = audio.with_suffix(".txt")
            if reference.is_file():
                samples.append((audio, reference.read_text(encoding="utf-8").strip()))
        if not samples:
            parser.error("no WAV samples with matching .txt reference transcripts were found")
        report = _benchmark(samples, dry_run=False)
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
