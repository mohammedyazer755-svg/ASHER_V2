"""Read-only readiness inventory. Does not open a stream or load speech models."""
from __future__ import annotations

import importlib.util
import json
import os

from asher.config import AsherConfig


def voice_readiness(config: AsherConfig, *, audio=None) -> dict:
    report = {
        "language": ','.join(getattr(config,'speech_languages',('en',))),
        "active_idle_seconds":getattr(config,'voice_idle_seconds',30),
        "wake_phrase": "Hey Asher",
        "sample_rate_hz": 16000,
        "microphone": {"status": "not_checked"},
        "speaker": {"status": "not_checked"},
        "whisper": {"dependency_present": importlib.util.find_spec("faster_whisper") is not None,
                    "model": config.whisper_model, "weights": "NOT_CHECKED"},
        "barge_in": "Explicit PTT/Stop; acoustic commands suppressed during TTS and echo tail",
        "voice_quality": "OWNER_TRIALS_REQUIRED",
    }
    try:
        if audio is None:
            import sounddevice as audio
        device = audio.query_devices(config.microphone_index, "input")
        report["microphone"] = {"status": "listed", "name": str(device["name"]),
                                 "default_sample_rate_hz": float(device["default_samplerate"])}
        try:
            audio.check_input_settings(device=config.microphone_index, channels=1, dtype="int16", samplerate=16000)
            report["microphone"]["pcm16_mono_16khz_supported"] = True
        except Exception:
            report["microphone"]["pcm16_mono_16khz_supported"] = False
    except Exception as error:
        report["microphone"] = {"status": "unavailable", "error_type": type(error).__name__}
    try:
        device = audio.query_devices(kind="output")
        report["speaker"] = {"status": "listed_not_playback_tested", "name": str(device["name"])}
    except Exception as error:
        report["speaker"] = {"status": "unavailable", "error_type": type(error).__name__}
    if os.name == 'nt':
        try:
            from asher.tools.windows import WindowsCoreAudioEndpoint
            with WindowsCoreAudioEndpoint(capture=True) as endpoint:
                state = endpoint.read()
            report['default_windows_input'] = {'muted':state.muted, 'volume_percent':round(state.volume*100)}
        except OSError:
            report['default_windows_input'] = {'status':'unavailable'}
    path = config.runtime.root / "voiceguard" / "enrollment_registry.json"
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(value, dict):
            raise ValueError("Invalid registry")
        report["voiceguard"] = {"status": "registry_present_not_authenticated",
                                "speaker_binding_present": bool(value.get("active_model")),
                                "wake_binding_present": bool(value.get("wake_word_model"))}
    except FileNotFoundError:
        report["voiceguard"] = {"status": "not_enrolled_guest_policy_applies"}
    except Exception:
        report["voiceguard"] = {"status": "invalid_registry_private_access_locked"}
    return report
